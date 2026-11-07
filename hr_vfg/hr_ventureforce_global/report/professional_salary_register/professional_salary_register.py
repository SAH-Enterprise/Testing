# Copyright (c) 2026, VFG and contributors
# For license information, please see license.txt

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate


MONTH_MAP = {
	"January": 1,
	"February": 2,
	"March": 3,
	"April": 4,
	"May": 5,
	"June": 6,
	"July": 7,
	"August": 8,
	"September": 9,
	"October": 10,
	"November": 11,
	"December": 12,
}


def execute(filters=None):
	filters = frappe._dict(filters or {})
	validate_filters(filters)

	slips = get_salary_slips(filters)
	if not slips:
		return get_base_columns(), [], _("No salary slips found for the selected filters.")

	earning_types, deduction_types = get_component_types(slips)
	columns = get_columns(earning_types, deduction_types)
	earn_map, ded_map = get_component_maps(slips)

	data = build_rows(filters, slips, earning_types, deduction_types, earn_map, ded_map)
	chart = build_chart(data)
	summary = build_summary(data)
	return columns, data, None, chart, summary


def validate_filters(filters):
	if not filters.get("company"):
		frappe.throw(_("Please select Company"))
	if not filters.get("month"):
		frappe.throw(_("Please select Month"))
	if not filters.get("year"):
		frappe.throw(_("Please select Year"))


def get_salary_slips(filters):
	conditions = ["ss.company = %(company)s"]
	values = {"company": filters.company}

	# Prefer custom month/year fields when populated; also match by start_date month/year
	month_name = filters.month
	month_num = MONTH_MAP.get(month_name)
	year = str(filters.year).strip()
	values.update({"month_name": month_name, "month_num": month_num, "year": year})

	conditions.append(
		"""(
			(IFNULL(ss.month, '') = %(month_name)s AND IFNULL(ss.year, '') = %(year)s)
			OR (MONTH(ss.start_date) = %(month_num)s AND YEAR(ss.start_date) = %(year)s)
		)"""
	)

	docstatus = filters.get("docstatus") or "Submitted"
	if docstatus == "Submitted":
		conditions.append("ss.docstatus = 1")
	elif docstatus == "Draft":
		conditions.append("ss.docstatus = 0")
	elif docstatus == "Cancelled":
		conditions.append("ss.docstatus = 2")

	if filters.get("department"):
		conditions.append("ss.department = %(department)s")
		values["department"] = filters.department
	if filters.get("designation"):
		conditions.append("ss.designation = %(designation)s")
		values["designation"] = filters.designation
	if filters.get("employee"):
		conditions.append("ss.employee = %(employee)s")
		values["employee"] = filters.employee

	where = " AND ".join(conditions)
	return frappe.db.sql(
		f"""
		SELECT
			ss.name, ss.employee, ss.employee_name, ss.biometric_id,
			ss.department, ss.designation, ss.branch, ss.company,
			ss.start_date, ss.end_date, ss.posting_date, ss.payroll_entry,
			ss.present_days, ss.payment_days, ss.absent_days,
			ss.basic_salary, ss.gross_pay, ss.total_deduction, ss.net_pay, ss.rounded_total,
			ss.custom_total_over_time_le, ss.total_loan_repayment, ss.docstatus
		FROM `tabSalary Slip` ss
		WHERE {where}
		ORDER BY IFNULL(ss.department, 'zzz'), ss.employee_name, ss.employee
		""",
		values,
		as_dict=True,
	)


def get_component_types(slips):
	names = [s.name for s in slips]
	rows = frappe.db.sql(
		"""
		SELECT DISTINCT sd.salary_component, sd.parentfield
		FROM `tabSalary Detail` sd
		WHERE sd.parent IN %(names)s
			AND sd.parenttype = 'Salary Slip'
			AND IFNULL(sd.amount, 0) != 0
		ORDER BY sd.parentfield, sd.salary_component
		""",
		{"names": names},
		as_dict=True,
	)
	# Skip "Basic" earning — already shown via basic_salary column (avoids duplicate Basic)
	earnings = [
		r.salary_component
		for r in rows
		if r.parentfield == "earnings" and (r.salary_component or "").strip().lower() != "basic"
	]
	deductions = [r.salary_component for r in rows if r.parentfield == "deductions"]
	return earnings, deductions


def get_component_maps(slips):
	names = [s.name for s in slips]
	rows = frappe.db.sql(
		"""
		SELECT sd.parent, sd.parentfield, sd.salary_component, SUM(sd.amount) AS amount
		FROM `tabSalary Detail` sd
		WHERE sd.parent IN %(names)s AND sd.parenttype = 'Salary Slip'
		GROUP BY sd.parent, sd.parentfield, sd.salary_component
		""",
		{"names": names},
		as_dict=True,
	)
	earn_map, ded_map = {}, {}
	for r in rows:
		target = earn_map if r.parentfield == "earnings" else ded_map
		target.setdefault(r.parent, {})[r.salary_component] = flt(r.amount)
	return earn_map, ded_map


def get_base_columns():
	return get_columns([], [])


def get_columns(earning_types, deduction_types):
	columns = [
		{"label": _("S.No"), "fieldname": "s_no", "fieldtype": "Data", "width": 45},
		{"label": _("Biometric ID"), "fieldname": "biometric_id", "fieldtype": "Data", "width": 90},
		{"label": _("Employee Name"), "fieldname": "employee_name", "fieldtype": "Data", "width": 200},
		{"label": _("Designation"), "fieldname": "designation", "fieldtype": "Data", "width": 150},
		{"label": _("Department"), "fieldname": "department", "fieldtype": "Data", "width": 150},
		{"label": _("Days Worked"), "fieldname": "present_days", "fieldtype": "Float", "width": 85, "precision": 0},
		{"label": _("Basic"), "fieldname": "basic_salary", "fieldtype": "Currency", "width": 95, "precision": 0},
	]

	for component in earning_types:
		columns.append(
			{
				"label": _(component),
				"fieldname": frappe.scrub(component),
				"fieldtype": "Currency",
				"width": 110,
				"precision": 0,
			}
		)

	columns.extend(
		[
			{"label": _("Gross Pay"), "fieldname": "gross_pay", "fieldtype": "Currency", "width": 110, "precision": 0},
		]
	)

	for component in deduction_types:
		columns.append(
			{
				"label": _(component),
				"fieldname": frappe.scrub(component),
				"fieldtype": "Currency",
				"width": 110,
				"precision": 0,
			}
		)

	columns.extend(
		[
			{"label": _("Total Deduction"), "fieldname": "total_deduction", "fieldtype": "Currency", "width": 120, "precision": 0},
			{"label": _("Net Payable"), "fieldname": "net_pay", "fieldtype": "Currency", "width": 120, "precision": 0},
			{
				"label": _("Employee Signature"),
				"fieldname": "employee_signature",
				"fieldtype": "Data",
				"width": 140,
			},
		]
	)
	return columns


def build_rows(filters, slips, earning_types, deduction_types, earn_map, ded_map):
	group = cint(filters.get("group_by_department"))
	data = []
	serial = 0
	grand = blank_totals(earning_types, deduction_types)

	def flush_department(dept_label, dept_rows, dept_totals):
		if not dept_rows:
			return
		data.append(
			{
				"s_no": "",
				"salary_slip_id": "",
				"employee": "",
				"biometric_id": "",
				"employee_name": "",
				"designation": "",
				"department": "",
				"department_label": f"{dept_label or 'No Department'} ({len(dept_rows)})",
				"is_department_header": 1,
				"indent": 0,
			}
		)
		data.extend(dept_rows)
		total_row = make_total_row(_("Department Total"), dept_totals, earning_types, deduction_types)
		data.append(total_row)

	current_dept = None
	dept_rows = []
	dept_totals = blank_totals(earning_types, deduction_types)

	for ss in slips:
		serial += 1
		row = {
			"s_no": serial,
			"salary_slip_id": ss.name,
			"employee": ss.employee,
			"biometric_id": ss.biometric_id or "",
			"employee_name": ss.employee_name,
			"designation": ss.designation,
			"department": ss.department,
			"present_days": flt(ss.present_days or ss.payment_days),
			"basic_salary": flt(ss.basic_salary),
			"gross_pay": flt(ss.gross_pay),
			"total_deduction": flt(ss.total_deduction) + flt(ss.total_loan_repayment),
			"net_pay": flt(ss.rounded_total or ss.net_pay),
			"employee_signature": "",
			"indent": 1 if group else 0,
		}

		earn = earn_map.get(ss.name, {})
		ded = ded_map.get(ss.name, {})
		for c in earning_types:
			row[frappe.scrub(c)] = flt(earn.get(c))
		for c in deduction_types:
			row[frappe.scrub(c)] = flt(ded.get(c))

		accumulate(grand, row, earning_types, deduction_types)

		if group:
			dept = ss.department or "No Department"
			if current_dept is None:
				current_dept = dept
			if dept != current_dept:
				flush_department(current_dept, dept_rows, dept_totals)
				current_dept = dept
				dept_rows = []
				dept_totals = blank_totals(earning_types, deduction_types)
			dept_rows.append(row)
			accumulate(dept_totals, row, earning_types, deduction_types)
		else:
			data.append(row)

	if group:
		flush_department(current_dept, dept_rows, dept_totals)

	grand_row = make_total_row(_("Grand Total"), grand, earning_types, deduction_types)
	grand_row["is_grand_total"] = 1
	data.append(grand_row)
	return data


def blank_totals(earning_types, deduction_types):
	t = {
		"count": 0,
		"present_days": 0.0,
		"basic_salary": 0.0,
		"gross_pay": 0.0,
		"total_deduction": 0.0,
		"net_pay": 0.0,
	}
	for c in earning_types + deduction_types:
		t[frappe.scrub(c)] = 0.0
	return t


def accumulate(totals, row, earning_types, deduction_types):
	totals["count"] += 1
	for key in ("present_days", "basic_salary", "gross_pay", "total_deduction", "net_pay"):
		totals[key] += flt(row.get(key))
	for c in earning_types + deduction_types:
		field = frappe.scrub(c)
		totals[field] += flt(row.get(field))


def make_total_row(label, totals, earning_types, deduction_types):
	row = {
		"s_no": "",
		"employee_name": label,
		"is_total_row": 1,
		"present_days": totals["present_days"],
		"basic_salary": totals["basic_salary"],
		"gross_pay": totals["gross_pay"],
		"total_deduction": totals["total_deduction"],
		"net_pay": totals["net_pay"],
		"employee_signature": "",
		"indent": 0,
	}
	for c in earning_types + deduction_types:
		field = frappe.scrub(c)
		row[field] = totals[field]
	return row


def build_chart(data):
	labels, values = [], []
	for row in data:
		if row.get("is_department_header"):
			labels.append((row.get("department_label") or "").replace("▶ ", "")[:28])
		elif row.get("is_total_row") and row.get("employee_name") not in (_("Grand Total"),):
			# pair with previous department label
			if labels and len(values) < len(labels):
				values.append(flt(row.get("net_pay")))
	# If no department grouping, skip chart
	if not labels or len(values) != len(labels):
		# fallback: top employees by net
		emp_rows = [r for r in data if r.get("employee") and not r.get("is_total_row")]
		emp_rows = sorted(emp_rows, key=lambda r: flt(r.get("net_pay")), reverse=True)[:10]
		if not emp_rows:
			return None
		return {
			"data": {
				"labels": [r.get("employee_name") for r in emp_rows],
				"datasets": [{"name": _("Net Payable"), "values": [flt(r.get("net_pay")) for r in emp_rows]}],
			},
			"type": "bar",
		}
	return {
		"data": {
			"labels": labels,
			"datasets": [{"name": _("Net Payable"), "values": values}],
		},
		"type": "bar",
	}


def build_summary(data):
	grand = next((r for r in data if r.get("is_grand_total")), None)
	employees = sum(
		1
		for r in data
		if r.get("employee") and not r.get("is_total_row") and not r.get("is_department_header")
	)
	if not grand:
		return []
	return [
		{"value": employees, "label": _("Employees"), "datatype": "Int"},
		{"value": grand.get("gross_pay"), "label": _("Gross Pay"), "datatype": "Currency"},
		{"value": grand.get("total_deduction"), "label": _("Total Deductions"), "datatype": "Currency"},
		{"value": grand.get("net_pay"), "label": _("Net Payable"), "datatype": "Currency"},
	]
