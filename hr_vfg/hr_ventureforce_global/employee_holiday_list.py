# Copyright (c) 2026, HR VFG and contributors
# License: MIT

"""Auto-assign Holiday List + Holiday List Assignment for new employees."""

from __future__ import unicode_literals

import frappe
from frappe.utils import getdate, today


def employee_after_insert(doc, method=None):
	ensure_employee_holiday_list(doc.name)


def employee_on_update(doc, method=None):
	# Backfill when holiday list / assignment still missing (e.g. shift added later).
	if doc.status == "Left":
		return
	has_hl = bool(doc.holiday_list)
	has_hla = frappe.db.exists(
		"Holiday List Assignment", {"assigned_to": doc.name, "docstatus": 1}
	)
	if has_hl and has_hla:
		return
	ensure_employee_holiday_list(doc.name)


def shift_assignment_on_submit(doc, method=None):
	"""When a shift is submitted, fill holiday list from Shift Type if still blank."""
	if not doc.employee:
		return
	ensure_employee_holiday_list(doc.employee, preferred_shift_type=doc.shift_type)


def ensure_employee_holiday_list(employee, preferred_shift_type=None):
	"""Set Employee.holiday_list and create a submitted Holiday List Assignment if missing."""
	if not employee or not frappe.db.exists("Employee", employee):
		return None

	emp = frappe.db.get_value(
		"Employee",
		employee,
		["name", "holiday_list", "date_of_joining", "department", "designation", "company", "status"],
		as_dict=True,
	)
	if not emp or emp.status == "Left":
		return None

	holiday_list = emp.holiday_list or _resolve_holiday_list(
		emp, preferred_shift_type=preferred_shift_type
	)
	if not holiday_list:
		return None

	if not emp.holiday_list:
		frappe.db.set_value(
			"Employee", employee, "holiday_list", holiday_list, update_modified=False
		)

	_ensure_holiday_list_assignment(employee, holiday_list, emp.date_of_joining)
	return holiday_list


def _resolve_holiday_list(emp, preferred_shift_type=None):
	# 1) Shift Type on preferred / active shift assignment
	shift_type = preferred_shift_type
	if not shift_type:
		shift_type = frappe.db.sql(
			"""
			SELECT shift_type FROM `tabShift Assignment`
			WHERE employee=%s AND docstatus=1 AND status='Active'
			ORDER BY start_date DESC, creation DESC
			LIMIT 1
			""",
			(emp.name,),
		)
		shift_type = shift_type[0][0] if shift_type else None

	if shift_type:
		hl = frappe.db.get_value("Shift Type", shift_type, "holiday_list")
		if hl:
			return hl

	# 2) Most common list for same designation in department
	if emp.department and emp.designation:
		hl = frappe.db.sql(
			"""
			SELECT holiday_list FROM `tabEmployee`
			WHERE status='Active' AND department=%s AND designation=%s
			  AND IFNULL(holiday_list,'')!='' AND name!=%s
			GROUP BY holiday_list
			ORDER BY COUNT(*) DESC
			LIMIT 1
			""",
			(emp.department, emp.designation, emp.name),
		)
		if hl:
			return hl[0][0]

	# 3) Most common list in department
	if emp.department:
		hl = frappe.db.sql(
			"""
			SELECT holiday_list FROM `tabEmployee`
			WHERE status='Active' AND department=%s
			  AND IFNULL(holiday_list,'')!='' AND name!=%s
			GROUP BY holiday_list
			ORDER BY COUNT(*) DESC
			LIMIT 1
			""",
			(emp.department, emp.name),
		)
		if hl:
			return hl[0][0]

	# 4) Company default
	if emp.company:
		hl = frappe.db.get_value("Company", emp.company, "default_holiday_list")
		if hl:
			return hl

	# 5) Site fallback — prefer B (majority), else any list
	if frappe.db.exists("Holiday List", "Holiday List B"):
		return "Holiday List B"
	if frappe.db.exists("Holiday List", "Holiday List A"):
		return "Holiday List A"
	lists = frappe.get_all("Holiday List", pluck="name", limit=1)
	return lists[0] if lists else None


def _ensure_holiday_list_assignment(employee, holiday_list, joining_date=None):
	if frappe.db.exists(
		"Holiday List Assignment", {"assigned_to": employee, "docstatus": 1}
	):
		return

	from_date = getdate(joining_date or today())
	doc = frappe.new_doc("Holiday List Assignment")
	doc.naming_series = "HR-HLA-.YYYY.-"
	doc.applicable_for = "Employee"
	doc.assigned_to = employee
	doc.holiday_list = holiday_list
	doc.from_date = from_date
	doc.insert(ignore_permissions=True)
	doc.submit()
