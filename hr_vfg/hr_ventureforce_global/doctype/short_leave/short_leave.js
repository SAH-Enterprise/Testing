// Copyright (c) 2026, VFG and contributors

frappe.ui.form.on("Short Leave", {
	refresh(frm) {
		setup_approver_options(frm);
		setup_approval_buttons(frm);
		setup_attendance_sync(frm);
		set_field_read_only(frm);
		show_variance_indicator(frm);
	},

	approver_label(frm) {
		sync_approver_user(frm);
	},

	going_time(frm) {
		calculate_hours_preview(frm);
	},

	return_time(frm) {
		calculate_hours_preview(frm);
	},

	leave_date(frm) {
		calculate_hours_preview(frm);
	},
});

function setup_approver_options(frm) {
	if (frm.is_new() || frm.doc.docstatus === 0) {
		frappe.call({
			method: "hr_vfg.hr_ventureforce_global.doctype.short_leave.short_leave.get_short_leave_approver_options",
			callback(r) {
				const rows = r.message || [];
				if (!rows.length) return;
				const labels = rows.map((row) => row.label).join("\n");
				frm.set_df_property("approver_label", "options", labels);
				frm._approver_map = Object.fromEntries(rows.map((row) => [row.label, row.user]));
				if (frm.doc.approver_label) {
					sync_approver_user(frm);
				}
			},
		});
	}
}

function sync_approver_user(frm) {
	const user = (frm._approver_map || {})[frm.doc.approver_label];
	if (user) {
		frm.set_value("approver", user);
	}
}

function calculate_hours_preview(frm) {
	if (!frm.doc.going_time || !frm.doc.return_time || !frm.doc.leave_date) return;
	const start = frappe.datetime.str_to_obj(`${frm.doc.leave_date} ${frm.doc.going_time}`);
	const end = frappe.datetime.str_to_obj(`${frm.doc.leave_date} ${frm.doc.return_time}`);
	if (end <= start) return;
	const hours = (end - start) / (1000 * 60 * 60);
	frm.set_value("hours", flt(hours, 2));
}

function set_field_read_only(frm) {
	const pending = frm.doc.approval_status === "Pending Approval" && frm.doc.docstatus === 1;
	const closed = ["Approved", "Rejected"].includes(frm.doc.approval_status);
	frm.toggle_enable(["employee", "leave_date", "going_time", "return_time", "reason", "approver_label"], !pending && !closed);
}

function can_sync_punches(frm) {
	return (
		!frm.is_new() &&
		frm.doc.docstatus < 2 &&
		frm.doc.approval_status !== "Rejected" &&
		frm.doc.leave_date &&
		frm.doc.leave_date <= frappe.datetime.get_today()
	);
}

function setup_attendance_sync(frm) {
	render_actual_summary(frm);
	if (!can_sync_punches(frm)) return;

	frm.add_custom_button(__("Sync Attendance Punches"), () => {
		frappe.call({
			method: "hr_vfg.hr_ventureforce_global.doctype.short_leave.short_leave.sync_short_leave_attendance",
			args: { name: frm.doc.name },
			freeze: true,
			callback() {
				frm.reload_doc();
			},
		});
	}, __("Actions"));

	// Auto-sync once per form load; reloading re-runs refresh, so guard against a loop
	// when punches are still missing (Partial / Not Found).
	if (frm.doc.attendance_sync_status !== "Synced" && frm.__sl_synced !== frm.doc.name) {
		frm.__sl_synced = frm.doc.name;
		frappe.call({
			method: "hr_vfg.hr_ventureforce_global.doctype.short_leave.short_leave.sync_short_leave_attendance",
			args: { name: frm.doc.name, silent: 1 },
			callback(r) {
				const res = r.message || {};
				if (res.attendance_sync_status !== frm.doc.attendance_sync_status || res.actual_going_time !== frm.doc.actual_going_time) {
					frm.reload_doc();
				}
			},
		});
	}
}

function fmt_hm(hours) {
	const mins = Math.round(Math.abs(flt(hours)) * 60);
	return `${Math.floor(mins / 60)}h ${String(mins % 60).padStart(2, "0")}m`;
}

function fmt_time(t) {
	return t ? String(t).slice(0, 5) : "—";
}

function render_actual_summary(frm) {
	const field = frm.get_field("actual_summary");
	if (!field) return;
	const d = frm.doc;
	if (frm.is_new()) {
		field.$wrapper.empty();
		return;
	}

	const synced = d.attendance_sync_status === "Synced";
	const extra = flt(d.time_variance_hours);
	const late = flt(d.late_return_hours);
	const bad = synced && (extra > 0 || late > 0);
	const color = !synced ? "var(--text-muted)" : bad ? "var(--red-600)" : "var(--green-600)";

	const status_text = {
		Synced: bad ? __("More time than approved") : __("Within approved time"),
		Partial: __("Went out at {0}, return punch not found", [fmt_time(d.actual_going_time)]),
		"Not Found": __("No going punch found near the approved time"),
		Pending: __("Waiting for attendance punches"),
	}[d.attendance_sync_status || "Pending"];

	const row = (label, value, style = "") =>
		`<tr><td class="text-muted" style="padding:4px 12px 4px 0;">${label}</td><td style="padding:4px 0;font-weight:600;${style}">${value}</td></tr>`;

	field.$wrapper.html(`
		<div style="border:1px solid var(--border-color);border-left:4px solid ${color};border-radius:8px;padding:10px 14px;margin-bottom:8px;">
			<div style="font-weight:600;color:${color};margin-bottom:6px;">${status_text}</div>
			<table style="font-size:13px;">
				${row(__("Approved"), `${fmt_time(d.going_time)} → ${fmt_time(d.return_time)} &nbsp;(${fmt_hm(d.hours)})`)}
				${row(__("Actual"), `${fmt_time(d.actual_going_time)} → ${fmt_time(d.actual_return_time)}${synced ? ` &nbsp;(${fmt_hm(d.actual_hours)})` : ""}`)}
				${synced ? row(__("Extra time"), extra > 0 ? `+${fmt_hm(extra)}` : fmt_hm(0), extra > 0 ? "color:var(--red-600);" : "") : ""}
				${synced && d.return_time ? row(__("Returned late by"), late > 0 ? fmt_hm(late) : __("On time"), late > 0 ? "color:var(--red-600);" : "") : ""}
			</table>
		</div>`);
}

function show_variance_indicator(frm) {
	if (frm.is_new() || frm.doc.attendance_sync_status !== "Synced") return;
	const extra = flt(frm.doc.time_variance_hours);
	const late = flt(frm.doc.late_return_hours);
	if (extra > 0 || late > 0) {
		const parts = [];
		if (extra > 0) parts.push(__("{0} extra", [fmt_hm(extra)]));
		if (late > 0) parts.push(__("returned {0} late", [fmt_hm(late)]));
		frm.dashboard.add_indicator(__("Exceeded approved time: {0}", [parts.join(", ")]), "red");
	} else {
		frm.dashboard.add_indicator(__("Actual punch time within approved limit"), "green");
	}
}

function setup_approval_buttons(frm) {
	if (frm.doc.docstatus !== 1 || frm.doc.approval_status !== "Pending Approval") return;
	if (frm.doc.approver !== frappe.session.user && frappe.session.user !== "Administrator") return;

	frm.add_custom_button(__("Approve"), () => {
		frappe.call({
			method: "hr_vfg.hr_ventureforce_global.doctype.short_leave.short_leave.approve_short_leave",
			args: { name: frm.doc.name },
			freeze: true,
			callback() {
				frm.reload_doc();
			},
		});
	}, __("Actions")).addClass("btn-primary");

	frm.add_custom_button(__("Reject"), () => {
		frappe.prompt(
			[
				{
					fieldname: "remarks",
					fieldtype: "Small Text",
					label: __("Rejection Remarks"),
					reqd: 1,
				},
			],
			(values) => {
				frappe.call({
					method: "hr_vfg.hr_ventureforce_global.doctype.short_leave.short_leave.reject_short_leave",
					args: { name: frm.doc.name, remarks: values.remarks },
					freeze: true,
					callback() {
						frm.reload_doc();
					},
				});
			},
			__("Reject Short Leave"),
			__("Reject")
		);
	}, __("Actions"));
}
