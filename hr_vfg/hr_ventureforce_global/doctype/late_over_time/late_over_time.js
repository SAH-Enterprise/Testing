// Copyright (c) 2024, VFG and contributors
// For license information, please see license.txt

frappe.ui.form.on("Late Over Time", {
	get_data(frm) {
		frm.call({
			method: "get_data",
			doc: frm.doc,
			args: {},
			callback() {
				frm.reload_doc();
			},
		});
	},
});

function _recalcApprovedOvertimeForRow(frm, cdt, cdn) {
	const row = locals[cdt] && locals[cdt][cdn];
	if (!row) return;
	// Same calculation as on save (slab-aware for Weekly Off / Public Holiday)
	frappe.call({
		method: "hr_vfg.hr_ventureforce_global.doctype.late_over_time.late_over_time.get_row_overtime",
		args: { row: row, date: frm.doc.date },
		callback(r) {
			if (!r.message) return;
			frappe.model.set_value(cdt, cdn, "late_sitting", r.message.late_sitting);
			frappe.model.set_value(cdt, cdn, "approved_overtime", r.message.approved_overtime);
			if (r.message.weekend_holiday_ot_only) {
				frappe.model.set_value(cdt, cdn, "actual_overtime", r.message.approved_overtime);
			}
		},
	});
}

frappe.ui.form.on("Overtime Form CT", {
	check_out(frm, cdt, cdn) {
		_recalcApprovedOvertimeForRow(frm, cdt, cdn);
	},
});
