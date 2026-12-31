# -*- coding: utf-8 -*-
# Copyright (c) 2018, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

from __future__ import unicode_literals
import frappe
from frappe.model.document import Document
from frappe import msgprint, _
from erpnext.utilities.transaction_base import TransactionBase
from frappe.model.naming import make_autoname
from frappe.utils import date_diff, getdate, add_days, today, cstr, get_time
from datetime import datetime
from datetime import timedelta
import datetime
import time

class AttendanceLogs(TransactionBase):
	def validate(self):
		# Live machine sync can insert punches into Attendance Logs without
		# rewriting Employee Attendance on every punch (handled by the full sync).
		if self.flags.get("skip_employee_attendance"):
			return
		self.get_employee_attendance()

	def get_employee_attendance(self,force_update=False):
		mon = ["January", "February", "March", "April", "May", "June", "July", 
		"August", "September", "October", "November", "December"]
		att_det = str(self.attendance).split()
		# Always derive period from attendance_date, not raw machine string.
		# For overnight checkouts we intentionally shift attendance_date to previous day,
		# so month/year lookup must follow attendance_date to avoid creating next-month doc.
		att_date = frappe.utils.getdate(self.attendance_date)
		month_ = mon[int(att_date.month)-1]

		start_date = frappe.utils.get_first_day(att_date)
		end_date = frappe.utils.get_last_day(att_date)
		
		
		hr_settings = frappe.get_single('V HR Settings')
		if hr_settings.period_from != 1:
			if att_date.day < hr_settings.period_from:
				tempDate  = att_date
				if (tempDate.month-1) ==0:
					start_date = frappe.utils.getdate(str(tempDate.year-1)+"-"+str((tempDate.month-1)+12)+"-"+str(hr_settings.period_from))
				else:
					start_date = frappe.utils.getdate(str(tempDate.year)+"-"+str((tempDate.month-1))+"-"+str(hr_settings.period_from))
				end_date = frappe.utils.getdate(str(tempDate.year)+"-"+str(tempDate.month)+"-"+str(hr_settings.period_to))
				month_ = mon[tempDate.month-1]
		
			else:
				tempDate  = att_date
				start_date = frappe.utils.getdate(str(tempDate.year)+"-"+str(tempDate.month)+"-"+str(hr_settings.period_from))
				if tempDate.month == 12:
					end_date = frappe.utils.getdate(str(tempDate.year+1)+"-"+str(1)+"-"+str(hr_settings.period_to))
				else:
					end_date = frappe.utils.getdate(str(tempDate.year)+"-"+str(tempDate.month+1)+"-"+str(hr_settings.period_to))
				month_ = mon[tempDate.month]
		
		year  = end_date.year
		total_days = int(date_diff(end_date, start_date))+1

		biometric_id = self.biometric_id or (att_det[1] if len(att_det) > 1 else None)
		empl = frappe.db.sql(
			""" select name, employee_name, branch, department, user_id from `tabEmployee` where biometric_id=%s""",
			biometric_id,
		)
		if empl:
			res = frappe.db.sql(""" select name from `tabEmployee Attendance` where employee=%s and month=%s and year=%s""",
						(empl[0][0], month_,year))
			if res:
				if self.type == "Check In":
					doc = frappe.get_doc("Employee Attendance", res[0][0])
					for x_ in range(len(doc.table1)):
						
						if doc.table1[x_].get("type") != None and doc.table1[x_].get("type") != "" and force_update==False:
							continue
						if str(doc.table1[x_].date) == self.attendance_date:
							doc.table1[x_].ip = self.ip
							doc.table1[x_].check_in_1 = self.attendance_time
							#frappe.db.sql("update `tabEmployee Attendance Table` set ip=%s, check_in_1=%s where name=%s",(self.ip,self.attendance_time,doc.table1[x_].name))
							break
					#frappe.db.commit()
					doc.save(ignore_permissions=True)
				elif self.type == "Check Out":
					doc = frappe.get_doc("Employee Attendance", res[0][0])
					for x_ in range(len(doc.table1)):
						if doc.table1[x_].get("type") != None and doc.table1[x_].get("type") != "" and force_update==False:
							continue
						if str(doc.table1[x_].date) == self.attendance_date:
							doc.table1[x_].ip = self.ip
							doc.table1[x_].check_out_1 = self.attendance_time
							#frappe.db.sql("update `tabEmployee Attendance Table` set ip=%s, check_out_1=%s where name=%s",(self.ip,self.attendance_time,doc.table1[x_].name))
							break
					#frappe.db.commit()
					doc.save(ignore_permissions=True)
			else:
				today = datetime.date.today()
				day_ = datetime.date(today.year, today.month, 1)
				single_day = datetime.timedelta(days=1)
				m=0
				f=0
				sat = 0
				sun = 0
				while day_.month == today.month:
					if day_.weekday() == 6:
						sun+=1
					elif day_.weekday() == 5:
						sat+=1
					elif day_.weekday() == 4:
						f+=1
					else:
						m+=1
					day_ += single_day

				doc = frappe.new_doc("Employee Attendance")
				doc.employee = empl[0][0]
				doc.employee_name = empl[0][1]
				doc.biometric_id = biometric_id
				doc.month = month_
				doc.year = year
				da = start_date
				doc.unit = empl[0][2]
				doc.department = empl[0][3]
				doc.email_id = empl[0][4]
				emp_meta = frappe.db.get_value(
					"Employee",
					empl[0][0],
					["holiday_list", "date_of_joining"],
					as_dict=True,
				) or {}
				doc.holiday_list = emp_meta.get("holiday_list") or _holiday_list_from_shift(empl[0][0], self.attendance_date)
				doc.joining_date = emp_meta.get("date_of_joining")
				#doc.total_working_hours = (int(empl[0][4])*m)+(int(empl[0][5])*f)+(int(empl[0][6])*sat)+(int(empl[0][7])*sun)
				for x in range(total_days):
					pi = doc.append('table1', {"check_in_1":None,"check_out_1":None})
					pi.date = da
					if str(da) == str(self.attendance_date):
						if self.type == "Check In":
							pi.check_in_1 = att_det[4]
						if self.type == "Check Out":
							pi.check_out_1 = att_det[4]
					else:
						pi.check_in_1 = hr_settings.auto_fetch_check_in
						pi.check_out_1 = hr_settings.auto_fetch_check_out
					da = da + timedelta(days=1)
				doc.save(ignore_permissions=True)



@frappe.whitelist()
def sync_attendance(**args):
	condition = """
		where attendance_date between '{0}' and '{1}'
	""".format(args.get("from_date"),args.get("to_date"))
	if args.get("employee"):
		condition+=" and biometric_id='{0}' ".format(frappe.db.get_value("Employee",{"name":args.get("employee")},"biometric_id"))
	elif args.get("department"):
		rec = frappe.db.get_all("Employee",filters = {"department":args.get("department")},fields=["biometric_id"])
		condition += " and biometric_id in {0}".format(tuple([r.biometric_id for r in rec]))
	data = frappe.db.sql("""select name from `tabAttendance Logs` {condition} """.format(condition=condition),as_dict=1)
	
	for item in data:
		try:
			frappe.get_doc("Attendance Logs",item.name).get_employee_attendance()
		except:
			frappe.log_error(frappe.get_traceback() ,"Attendance Sync")


def _holiday_list_from_shift(employee, att_date):
	"""Use the shift's holiday list when the employee record has none."""
	att_date = getdate(att_date)
	shift_type = None
	assignment = frappe.db.sql(
		"""
		SELECT shift_type FROM `tabShift Assignment`
		WHERE employee=%s AND docstatus=1 AND start_date<=%s
		  AND (end_date IS NULL OR end_date='' OR end_date>=%s)
		ORDER BY start_date DESC, creation DESC
		LIMIT 1
		""",
		(employee, att_date, att_date),
	)
	if assignment:
		shift_type = assignment[0][0]
	if not shift_type:
		return None
	return frappe.db.get_value("Shift Type", shift_type, "holiday_list")


def _machine_calendar_date(log):
	"""Device punch date. Older checkout sync stores overnight outs on the previous day."""
	raw = ""
	if isinstance(log, dict):
		raw = cstr(log.get("attendance"))
		stored = log.get("attendance_date")
	else:
		raw = cstr(getattr(log, "attendance", None))
		stored = getattr(log, "attendance_date", None)
	for part in raw.split():
		if len(part) == 10 and part[4] == "-" and part[7] == "-":
			try:
				return getdate(part)
			except Exception:
				break
	return getdate(stored)


def _accumulate_punch(punches, bio_to_emp, log):
	bio = cstr(log.biometric_id)
	if bio not in bio_to_emp:
		bio_to_emp[bio] = frappe.db.get_value("Employee", {"biometric_id": bio}, "name")
	employee = bio_to_emp.get(bio)
	if not employee:
		return

	calendar_date = _machine_calendar_date(log)
	att_time = cstr(log.attendance_time)
	log_type = cstr(log.type)
	try:
		punch_dt = datetime.datetime.combine(calendar_date, get_time(att_time))
	except Exception:
		punch_dt = None

	att_date = calendar_date
	if log_type == "Check Out":
		att_date = _checkout_target_date(employee, calendar_date, att_time)

	key = (employee, str(att_date))
	slot = punches.setdefault(key, {"check_in": None, "check_out": None, "ip": log.ip})
	if log_type == "Check In":
		prev = slot.get("check_in_dt")
		if slot["check_in"] is None or (punch_dt and (not prev or punch_dt < prev)):
			slot["check_in"] = att_time
			slot["check_in_dt"] = punch_dt
			slot["ip"] = log.ip
	elif log_type == "Check Out":
		if not _should_keep_checkout(
			slot.get("check_out"),
			att_time,
			punch_dt,
			slot.get("check_out_dt"),
		):
			return
		slot["check_out"] = att_time
		slot["check_out_dt"] = punch_dt
		slot["ip"] = log.ip


def _checkout_target_date(employee, att_date, att_time):
	"""If checkout is before shift start, it belongs to the previous working day."""
	att_date = getdate(att_date)
	if not employee or not att_time:
		return att_date
	try:
		parts = str(att_time).split(":")
		punch = timedelta(hours=int(parts[0]), minutes=int(parts[1]))
	except Exception:
		return att_date

	assignment = frappe.db.sql(
		"""
		SELECT shift_type FROM `tabShift Assignment`
		WHERE employee=%s AND docstatus < 2 AND start_date <= %s
		  AND (end_date IS NULL OR end_date = '' OR end_date >= %s)
		ORDER BY start_date DESC, creation DESC
		LIMIT 1
		""",
		(employee, att_date, att_date),
		as_dict=True,
	)
	if not assignment:
		assignment = frappe.db.sql(
			"""
			SELECT shift_type FROM `tabShift Assignment`
			WHERE employee=%s AND docstatus < 2 AND start_date <= %s
			ORDER BY start_date DESC, creation DESC
			LIMIT 1
			""",
			(employee, att_date),
			as_dict=True,
		)
	if not assignment:
		return att_date
	start_time = frappe.db.get_value("Shift Type", assignment[0].shift_type, "start_time")
	if not start_time:
		return att_date
	start_s = str(start_time).split(":")
	shift_start = timedelta(hours=int(start_s[0]), minutes=int(start_s[1]))
	if punch < shift_start:
		return add_days(att_date, -1)
	return att_date


def _checkout_hour(att_time):
	try:
		return get_time(cstr(att_time)).hour
	except Exception:
		return 12


def _should_keep_checkout(existing_out, new_out, new_punch_dt, existing_punch_dt):
	"""Prefer evening outs over ZK ghost 00:00–04:59 replays.

	Legitimate after-midnight outs (hour < 5) are kept when no evening out exists.
	"""
	new_early = _checkout_hour(new_out) < 5
	if existing_out is None:
		return True
	ex_early = _checkout_hour(existing_out) < 5
	if new_early and not ex_early:
		return False
	if not new_early and ex_early:
		return True
	if new_punch_dt and existing_punch_dt:
		return new_punch_dt >= existing_punch_dt
	if new_punch_dt and not existing_punch_dt:
		return True
	return False


@frappe.whitelist()
def apply_logs_to_employee_attendance(from_date=None, to_date=None, biometric_ids=None):
	"""Rebuild check-in/out on Employee Attendance from Attendance Logs.

	Live machine sync stores punches but skips sheet updates. This copies first
	check-in and last check-out onto the monthly sheet and saves once per employee.

	After-midnight checkouts (before shift start) map to the previous day.
	The shift is applied once from the device punch date, including older logs
	whose attendance_date was already moved back by checkout sync.
	Early 00:00–04:59 punches are ignored only when an evening checkout already
	exists for that day (ZK ghost replay) — not when they are the real out punch.
	"""
	from_date = getdate(from_date or add_days(today(), -1))
	to_date = getdate(to_date or today())
	if isinstance(biometric_ids, str):
		biometric_ids = frappe.parse_json(biometric_ids)

	# Include next day so 00:00–shift-start outs can map back into the range
	log_to = add_days(to_date, 1)
	log_filters = {"attendance_date": ["between", [str(from_date), str(log_to)]]}
	if biometric_ids:
		log_filters["biometric_id"] = ["in", biometric_ids]

	logs = frappe.get_all(
		"Attendance Logs",
		filters=log_filters,
		fields=["biometric_id", "attendance_date", "attendance_time", "type", "ip", "attendance"],
		order_by="attendance_date, attendance_time",
	)
	if not logs:
		return {"updated": 0, "employees": 0}

	bio_to_emp = {}
	punches = {}  # (employee, date_str) -> {in, out, ip}

	for log in logs:
		_accumulate_punch(punches, bio_to_emp, log)

	employees = sorted({emp for emp, _ in punches})
	owned_checkouts = {}
	for (emp, day), slot in punches.items():
		if slot.get("check_out"):
			owned_checkouts.setdefault(emp, {}).setdefault(day, set()).add(cstr(slot["check_out"]))
	updated_docs = 0
	updated_rows = 0
	errors = 0
	months = [
		"January", "February", "March", "April", "May", "June",
		"July", "August", "September", "October", "November", "December",
	]

	for employee in employees:
		# Cover month of from_date and to_date (overnight can shift a day back).
		month_keys = set()
		for d in (from_date, to_date, add_days(from_date, -1)):
			month_keys.add((months[d.month - 1], str(d.year)))
		ea_names = []
		for month_, year in month_keys:
			name = frappe.db.get_value(
				"Employee Attendance",
				{"employee": employee, "month": month_, "year": year},
				"name",
			)
			if name:
				ea_names.append(name)
		created_sheet = False
		if not ea_names:
			bio = frappe.db.get_value("Employee", employee, "biometric_id")
			log_name = frappe.db.sql(
				"""
				SELECT name FROM `tabAttendance Logs`
				WHERE biometric_id=%s AND attendance_date BETWEEN %s AND %s
				ORDER BY attendance_date ASC, attendance_time ASC
				LIMIT 1
				""",
				(bio, from_date, log_to),
			)
			if not log_name:
				continue
			try:
				frappe.get_doc("Attendance Logs", log_name[0][0]).get_employee_attendance()
				frappe.db.commit()
				created_sheet = True
			except Exception:
				errors += 1
				frappe.db.rollback()
				frappe.log_error(frappe.get_traceback(), "Apply Attendance Logs")
				continue
			for month_, year in month_keys:
				name = frappe.db.get_value(
					"Employee Attendance",
					{"employee": employee, "month": month_, "year": year},
					"name",
				)
				if name and name not in ea_names:
					ea_names.append(name)
		if not ea_names:
			continue

		if created_sheet:
			# A new joiner has no sheet yet. Live sync only passes yesterday/today,
			# so load every punch that belongs on the new monthly sheet.
			bio = cstr(frappe.db.get_value("Employee", employee, "biometric_id"))
			bounds = frappe.db.sql(
				"""
				SELECT MIN(date), MAX(date)
				FROM `tabEmployee Attendance Table`
				WHERE parent=%s
				""",
				ea_names[0],
			)
			if bounds and bounds[0][0]:
				extra_logs = frappe.get_all(
					"Attendance Logs",
					filters={
						"biometric_id": bio,
						"attendance_date": ["between", [str(bounds[0][0]), str(add_days(bounds[0][1], 1))]],
					},
					fields=["biometric_id", "attendance_date", "attendance_time", "type", "ip", "attendance"],
					order_by="attendance_date, attendance_time",
				)
				for log in extra_logs:
					_accumulate_punch(punches, bio_to_emp, log)

		for ea_name in ea_names:
			try:
				doc = frappe.get_doc("Employee Attendance", ea_name)
				changed = False
				for row in doc.table1:
					if cstr(row.get("type")) == "Adjustment":
						continue
					row_date = getdate(row.date)
					in_range = from_date <= row_date <= to_date
					slot = punches.get((employee, str(row.date)))
					if not slot and not in_range:
						continue
					if slot and slot["check_in"] and cstr(row.check_in_1) != slot["check_in"]:
						row.check_in_1 = slot["check_in"]
						row.ip = slot["ip"]
						changed = True
						updated_rows += 1
					if slot and slot["check_out"] and cstr(row.check_out_1) != slot["check_out"]:
						row.check_out_1 = slot["check_out"]
						row.ip = slot["ip"]
						changed = True
						updated_rows += 1
					elif in_range and row.check_out_1 and not (slot and slot.get("check_out")):
						# Drop a checkout that the date fix moved onto another day.
						owned_elsewhere = any(
							cstr(row.check_out_1) in times and day != str(row.date)
							for day, times in (owned_checkouts.get(employee) or {}).items()
						)
						if owned_elsewhere:
							row.check_out_1 = None
							changed = True
							updated_rows += 1
				if changed:
					doc.save(ignore_permissions=True)
					updated_docs += 1
					frappe.db.commit()
			except Exception:
				errors += 1
				frappe.db.rollback()
				frappe.log_error(frappe.get_traceback(), "Apply Attendance Logs")

	return {
		"updated": updated_docs,
		"rows": updated_rows,
		"employees": len(employees),
		"errors": errors,
		"from_date": str(from_date),
		"to_date": str(to_date),
	}


MIN_AWAY_SECONDS = 15 * 60  # ignore tiny gaps / double-punch noise


def _seconds_to_hhmmss(seconds):
	sec = int(round(max(0, seconds or 0)))
	h, rem = divmod(sec, 3600)
	m, s = divmod(rem, 60)
	return f"{h:02d}:{m:02d}:{s:02d}"


def _time_to_seconds_of_day(val):
	if val is None or val == "":
		return None
	if isinstance(val, timedelta):
		return int(val.total_seconds())
	text = cstr(val).strip()
	if not text:
		return None
	parts = text.split(":")
	try:
		hours = int(float(parts[0]))
		minutes = int(float(parts[1])) if len(parts) > 1 else 0
		seconds = int(float(parts[2])) if len(parts) > 2 else 0
	except (TypeError, ValueError):
		return None
	return hours * 3600 + minutes * 60 + seconds


def apply_missing_short_leave_return(employee, att_date, summary):
	"""Count second sitting when short-leave return Check In is missing.

	Uses the approved short-leave return time through the final Check Out.
	The gap before that return time stays away time.
	"""
	if not employee or not att_date or not summary or not summary.get("orphan_out"):
		return summary

	leave = frappe.db.get_value(
		"Short Leave",
		{
			"employee": employee,
			"leave_date": getdate(att_date),
			"approval_status": "Approved",
			"docstatus": ["<", 2],
		},
		["return_time", "actual_return_time"],
		as_dict=True,
	)
	if not leave:
		return summary

	return_time = leave.actual_return_time or leave.return_time
	last_out = summary.get("last_out")
	return_seconds = _time_to_seconds_of_day(return_time)
	out_seconds = _time_to_seconds_of_day(last_out)
	if return_seconds is None or out_seconds is None:
		return summary
	if out_seconds <= return_seconds:
		out_seconds += 24 * 3600
	extra = out_seconds - return_seconds
	if extra <= 0:
		return summary

	summary["worked_seconds"] = int(summary.get("worked_seconds") or 0) + extra
	summary["away_seconds"] = max(0, int(summary.get("away_seconds") or 0) - extra)
	summary["worked_hhmmss"] = _seconds_to_hhmmss(summary["worked_seconds"])
	summary["away_hhmmss"] = _seconds_to_hhmmss(summary["away_seconds"]) if summary["away_seconds"] else None
	summary["short_leave_return_in"] = cstr(return_time)
	summary["short_leave_second_seconds"] = extra
	summary["short_leave_second_hhmmss"] = _seconds_to_hhmmss(extra)
	return summary


def get_day_punch_work_summary(employee, att_date, min_away_seconds=MIN_AWAY_SECONDS):
	"""Net worked time for a day from Attendance Logs, excluding mid-day away gaps.

	Pairs consecutive Check In → Check Out punches that belong to ``att_date``
	(after-midnight outs map back via ``_checkout_target_date``).

	Example (Weekly Off with short exit):
	  In 09:02, Out 16:13, In 20:00, Out 00:22
	  → worked = (09:02–16:13) + (20:00–00:22); away = 16:13–20:00

	Returns dict with worked_seconds, away_seconds, timeline, segments — or None.
	"""
	if not employee or not att_date:
		return None

	att_date = getdate(att_date)
	biometric_id = frappe.db.get_value("Employee", employee, "biometric_id")
	if not biometric_id:
		return None

	logs = frappe.db.sql(
		"""
		SELECT attendance_date, attendance_time, type, attendance
		FROM `tabAttendance Logs`
		WHERE biometric_id=%s
		  AND attendance_date BETWEEN %s AND %s
		ORDER BY attendance_date ASC, attendance_time ASC
		""",
		(biometric_id, att_date, add_days(att_date, 1)),
		as_dict=True,
	)
	if not logs:
		return None

	day_punches = []
	seen = set()
	for log in logs:
		calendar_date = _machine_calendar_date(log)
		att_time = cstr(log.attendance_time)
		log_type = cstr(log.type)
		if log_type not in ("Check In", "Check Out"):
			continue
		try:
			punch_dt = datetime.datetime.combine(calendar_date, get_time(att_time))
		except Exception:
			continue

		target = calendar_date
		if log_type == "Check Out":
			target = _checkout_target_date(employee, calendar_date, att_time)
		if getdate(target) != att_date:
			continue

		# Deduplicate same timestamp+type (dual device)
		key = (punch_dt.replace(microsecond=0), log_type)
		if key in seen:
			continue
		seen.add(key)
		day_punches.append({"dt": punch_dt, "type": log_type, "time": att_time})

	if not day_punches:
		return None

	day_punches.sort(key=lambda p: p["dt"])

	# Pair In→Out; if multiple outs before next in, keep the best out
	# (prefer evening over ZK 00:00–04:59 ghost replay).
	segments = []
	open_in = None
	pending_out = None

	def _commit_segment():
		nonlocal open_in, pending_out
		if open_in and pending_out and pending_out["dt"] > open_in["dt"]:
			segments.append((open_in, pending_out))
		open_in = None
		pending_out = None

	for punch in day_punches:
		if punch["type"] == "Check In":
			_commit_segment()
			open_in = punch
			pending_out = None
		elif punch["type"] == "Check Out" and open_in and punch["dt"] > open_in["dt"]:
			if pending_out is None:
				pending_out = punch
			elif _should_keep_checkout(
				pending_out["time"], punch["time"], punch["dt"], pending_out["dt"]
			):
				pending_out = punch
	_commit_segment()

	first_in_punch = None
	last_out_punch = None
	for punch in day_punches:
		if punch["type"] == "Check In" and first_in_punch is None:
			first_in_punch = punch
		# True last checkout by clock time (do not drop after-midnight outs just
		# because a mid-day short-leave Check Out already exists).
		if punch["type"] == "Check Out":
			if last_out_punch is None or punch["dt"] >= last_out_punch["dt"]:
				last_out_punch = punch

	if not segments:
		return apply_missing_short_leave_return(employee, att_date, {
			"worked_seconds": 0,
			"away_seconds": 0,
			"timeline": "",
			"segments": [],
			"first_in": first_in_punch["time"] if first_in_punch else None,
			"last_out": last_out_punch["time"] if last_out_punch else None,
			"worked_hhmmss": "00:00:00",
			"away_hhmmss": None,
		})

	worked_seconds = 0
	for inn, out in segments:
		worked_seconds += (out["dt"] - inn["dt"]).total_seconds()

	away_seconds = 0
	for idx in range(len(segments) - 1):
		gap = (segments[idx + 1][0]["dt"] - segments[idx][1]["dt"]).total_seconds()
		if gap >= min_away_seconds:
			away_seconds += gap

	# Missing return Check In: last out is after last segment end with no new In.
	# Count that dead time as away so first→last span is not paid as OT.
	if last_out_punch and last_out_punch["dt"] > segments[-1][1]["dt"]:
		orphan_gap = (last_out_punch["dt"] - segments[-1][1]["dt"]).total_seconds()
		if orphan_gap >= min_away_seconds:
			away_seconds += orphan_gap

	# Also compare vs first-in → last-out span (handles single segment + late orphan out)
	if first_in_punch and last_out_punch and last_out_punch["dt"] > first_in_punch["dt"]:
		span_seconds = (last_out_punch["dt"] - first_in_punch["dt"]).total_seconds()
		implied_away = span_seconds - worked_seconds
		if implied_away >= min_away_seconds and implied_away > away_seconds:
			away_seconds = implied_away

	timeline = "; ".join(
		"{0}-{1}".format(inn["dt"].strftime("%H:%M"), out["dt"].strftime("%H:%M"))
		for inn, out in segments
	)

	orphan_out = None
	if last_out_punch and segments and last_out_punch["dt"] > segments[-1][1]["dt"]:
		orphan_out = {
			"time": last_out_punch["time"],
			"hhmm": last_out_punch["dt"].strftime("%H:%M"),
		}

	raw_punches = [
		{
			"time": p["time"],
			"hhmm": p["dt"].strftime("%H:%M:%S"),
			"type": p["type"],
		}
		for p in day_punches
	]

	return apply_missing_short_leave_return(employee, att_date, {
		"worked_seconds": int(max(0, worked_seconds)),
		"away_seconds": int(max(0, away_seconds)),
		"timeline": timeline,
		"segments": segments,
		"orphan_out": orphan_out,
		"raw_punches": raw_punches,
		"first_in": first_in_punch["time"] if first_in_punch else segments[0][0]["time"],
		"last_out": last_out_punch["time"] if last_out_punch else segments[-1][1]["time"],
		"worked_hhmmss": _seconds_to_hhmmss(worked_seconds),
		"away_hhmmss": _seconds_to_hhmmss(away_seconds) if away_seconds else None,
	})


def _get_short_leave_board_info(employee, att_date):
	"""Allowed short-leave limits + any leave linked to this attendance date."""
	info = {
		"allowed_hours": None,
		"max_per_month": None,
		"used_this_month": 0,
		"day_leave": None,
	}
	try:
		from hr_vfg.hr_ventureforce_global.doctype.short_leave_settings.short_leave_settings import (
			get_short_leave_settings,
		)
		from frappe.utils import flt, get_first_day, get_last_day

		settings = get_short_leave_settings()
		info["allowed_hours"] = flt(settings.max_hours_per_short_leave) or 0
		info["max_per_month"] = frappe.utils.cint(settings.max_short_leaves_per_month) or 0

		if not employee or not att_date:
			return info

		att_date = getdate(att_date)
		month_start = get_first_day(att_date)
		month_end = get_last_day(att_date)
		info["used_this_month"] = frappe.db.count(
			"Short Leave",
			{
				"employee": employee,
				"leave_date": ["between", [month_start, month_end]],
				"docstatus": ["<", 2],
			},
		)
		day_rows = frappe.get_all(
			"Short Leave",
			filters={"employee": employee, "leave_date": att_date, "docstatus": ["<", 2]},
			fields=[
				"name",
				"hours",
				"going_time",
				"return_time",
				"actual_hours",
				"approval_status",
				"attendance_sync_status",
			],
			limit=1,
		)
		if day_rows:
			info["day_leave"] = day_rows[0]
	except Exception:
		frappe.log_error(frappe.get_traceback(), "punch board short leave info")
	return info


def build_punch_sessions_html(summary, short_leave_info=None):
	"""Compact punch board: labels + values only."""
	import html as html_lib

	if not summary:
		return "<div style='padding:6px;color:#7a271a'>No attendance logs for this date.</div>"

	cell = "padding:6px 8px;border:1px solid #d0d7de;text-align:left"
	rows = []

	for idx, (inn, out) in enumerate(summary.get("segments") or [], start=1):
		hrs = _seconds_to_hhmmss((out["dt"] - inn["dt"]).total_seconds())
		rows.append(
			"<tr>"
			f"<td style='{cell}'>Session {idx}</td>"
			f"<td style='{cell}'>{inn['dt'].strftime('%H:%M:%S')}</td>"
			f"<td style='{cell}'>{out['dt'].strftime('%H:%M:%S')}</td>"
			f"<td style='{cell}'>{hrs}</td>"
			"</tr>"
		)

	orphan = summary.get("orphan_out")
	if orphan:
		out_lbl = html_lib.escape(str(orphan.get("time") or orphan.get("hhmm") or "—"))
		return_in = summary.get("short_leave_return_in")
		second_hrs = summary.get("short_leave_second_hhmmss")
		if return_in and second_hrs:
			in_lbl = html_lib.escape(cstr(return_in))
			hrs_lbl = html_lib.escape(cstr(second_hrs))
		else:
			in_lbl = "Missing In"
			hrs_lbl = "—"
		rows.append(
			"<tr>"
			f"<td style='{cell}'>Session 2</td>"
			f"<td style='{cell}'>{in_lbl}</td>"
			f"<td style='{cell}'>{out_lbl}</td>"
			f"<td style='{cell}'>{hrs_lbl}</td>"
			"</tr>"
		)

	if summary.get("away_hhmmss"):
		rows.append(
			"<tr>"
			f"<td style='{cell}' colspan='3'>Away Gap</td>"
			f"<td style='{cell}'>{summary['away_hhmmss']}</td>"
			"</tr>"
		)

	rows.append(
		"<tr>"
		f"<td style='{cell}' colspan='3'><b>Net Worked</b></td>"
		f"<td style='{cell}'><b>{summary.get('worked_hhmmss') or '00:00:00'}</b></td>"
		"</tr>"
	)

	punches = " | ".join(
		f"{html_lib.escape(str(p.get('hhmm') or ''))} {html_lib.escape(str(p.get('type') or ''))}"
		for p in (summary.get("raw_punches") or [])
	) or "—"

	sl = short_leave_info or {}
	allowed = sl.get("allowed_hours")
	max_m = sl.get("max_per_month")
	used_m = sl.get("used_this_month") or 0
	day_leave = sl.get("day_leave")

	sl_rows = []
	if allowed is not None:
		allowed_txt = f"{allowed:g} hour(s) per leave"
		if max_m:
			allowed_txt += f" | Max {max_m}/month | Used {used_m}/{max_m}"
		sl_rows.append(
			"<tr>"
			f"<td style='{cell}'>Short Leave Allowed</td>"
			f"<td style='{cell}' colspan='3'><b>{allowed_txt}</b></td>"
			"</tr>"
		)
	if day_leave:
		from frappe.utils import flt as _flt
		st = html_lib.escape(str(day_leave.get("approval_status") or "—"))
		hrs = _flt(day_leave.get("hours"))
		act = day_leave.get("actual_hours")
		gt = html_lib.escape(cstr(day_leave.get("going_time") or "—"))
		rt = html_lib.escape(cstr(day_leave.get("return_time") or "—"))
		act_txt = f" | Actual {_flt(act):g}h" if act not in (None, "", 0, 0.0) else ""
		sl_rows.append(
			"<tr>"
			f"<td style='{cell}'>Short Leave Today</td>"
			f"<td style='{cell}' colspan='3'>{st} | {hrs:g}h{act_txt} | {gt} → {rt}</td>"
			"</tr>"
		)
	elif summary.get("away_hhmmss") and allowed:
		sl_rows.append(
			"<tr>"
			f"<td style='{cell}'>Short Leave Today</td>"
			f"<td style='{cell}' colspan='3'>None | Gap {summary['away_hhmmss']} (allowed {allowed:g}h)</td>"
			"</tr>"
		)

	return (
		"<div style='border:1px solid #d0d7de;padding:8px;background:#fff;width:100%;"
		"box-sizing:border-box'>"
		"<table style='width:100%;border-collapse:collapse;font-size:12px'>"
		"<thead><tr style='background:#f6f8fa'>"
		f"<th style='{cell}'>Label</th>"
		f"<th style='{cell}'>In</th>"
		f"<th style='{cell}'>Out</th>"
		f"<th style='{cell}'>Hours</th>"
		"</tr></thead>"
		f"<tbody>{''.join(rows)}{''.join(sl_rows)}</tbody></table>"
		f"<div style='margin-top:6px;font-size:12px'><b>Punches:</b> {punches}</div>"
		"</div>"
	)


@frappe.whitelist()
def get_punch_sessions_board(employee, date):
	"""Return HTML + summary for Employee Attendance row UI."""
	summary = get_day_punch_work_summary(employee, date)
	sl_info = _get_short_leave_board_info(employee, date)
	safe = None
	if summary:
		safe = {
			"worked_hhmmss": summary.get("worked_hhmmss"),
			"away_hhmmss": summary.get("away_hhmmss"),
			"orphan_out": summary.get("orphan_out"),
			"raw_punches": summary.get("raw_punches") or [],
			"session_count": len(summary.get("segments") or []),
			"short_leave": sl_info,
		}
	return {
		"html": build_punch_sessions_html(summary, sl_info),
		"summary": safe,
	}
