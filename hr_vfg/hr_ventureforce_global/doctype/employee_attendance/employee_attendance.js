frappe.ui.form.on("Employee Attendance", {
	refresh(frm) {
		frm.add_custom_button(__("Refresh"), () => {
			frappe.call({
				method:
					"hr_vfg.hr_ventureforce_global.doctype.employee_attendance.employee_attendance.refresh_table",
				args: { docname: frm.doc.name },
				callback(response) {
					if (response.message) {
						frappe.msgprint(response.message);
						frm.reload_doc();
					}
				},
			});
		});
		bind_punch_board_on_grid(frm);
	},
});

frappe.ui.form.on("Employee Attendance Table", {
	form_render(frm, cdt, cdn) {
		render_punch_sessions_board(frm, cdt, cdn);
	},
	date(frm, cdt, cdn) {
		render_punch_sessions_board(frm, cdt, cdn);
	},
});

function bind_punch_board_on_grid(frm) {
	const grid = frm.fields_dict.table1 && frm.fields_dict.table1.grid;
	if (!grid || grid.__punch_board_bound) return;
	grid.__punch_board_bound = true;
	grid.wrapper.on("grid-row-open", () => {
		setTimeout(() => {
			const row = grid.get_open_form_row && grid.get_open_form_row();
			if (row && row.doc) {
				render_punch_sessions_board(frm, row.doc.doctype, row.doc.name);
			}
		}, 80);
	});
}

function get_row_html_field(frm, cdn) {
	const grid =
		frm.fields_dict.table1 && frm.fields_dict.table1.grid;
	const grid_row =
		grid &&
		grid.grid_rows_by_docname &&
		grid.grid_rows_by_docname[cdn];
	if (
		grid_row &&
		grid_row.grid_form &&
		grid_row.grid_form.fields_dict &&
		grid_row.grid_form.fields_dict.punch_segments_html
	) {
		return grid_row.grid_form.fields_dict.punch_segments_html;
	}
	return null;
}

function force_board_full_width(html_field) {
	if (!html_field || !html_field.$wrapper) return;
	const $w = html_field.$wrapper;
	// Break out of Frappe column layouts that squeeze the board
	$w.css({
		width: "100%",
		maxWidth: "100%",
		display: "block",
		clear: "both",
		float: "none",
	});
	$w.closest(".frappe-control").css({
		width: "100%",
		maxWidth: "100%",
		flex: "1 1 100%",
	});
	$w.closest(".form-column").css({
		width: "100%",
		maxWidth: "100%",
		flex: "1 1 100%",
	});
	$w.closest(".form-section").find(".section-body").css({
		display: "block",
	});
}

function render_punch_sessions_board(frm, cdt, cdn) {
	const row = locals[cdt] && locals[cdt][cdn];
	if (!row || !row.date || !frm.doc.employee) return;

	const html_field = get_row_html_field(frm, cdn);
	force_board_full_width(html_field);

	if (html_field && html_field.$wrapper) {
		html_field.$wrapper.html(
			"<div style='padding:12px;color:#64748b;border:1px dashed #cbd5e1;" +
				"border-radius:8px;width:100%;box-sizing:border-box'>" +
				"Loading punch sessions board…</div>"
		);
	}

	frappe.call({
		method:
			"hr_vfg.hr_ventureforce_global.doctype.attendance_logs.attendance_logs.get_punch_sessions_board",
		args: {
			employee: frm.doc.employee,
			date: row.date,
		},
		callback(r) {
			const html =
				(r.message && r.message.html) ||
				"<p style='color:#b42318'>Unable to load punch board.</p>";
			if (html_field && html_field.$wrapper) {
				force_board_full_width(html_field);
				html_field.$wrapper.html(
					"<div style='width:100%;box-sizing:border-box'>" + html + "</div>"
				);
			}
			if (r.message && r.message.summary) {
				const s = r.message.summary;
				if (s.orphan_out && !row.session_2_out) {
					frappe.model.set_value(cdt, cdn, "session_2_out", s.orphan_out.time);
					frappe.model.set_value(cdt, cdn, "session_2_hours", "MISSING IN");
				}
			}
		},
	});
}
