// Copyright (c) 2026, VFG and contributors
// For license information, please see license.txt

frappe.query_reports["Professional Salary Register"] = {
	filters: [
		{
			fieldname: "company",
			label: __("Company"),
			fieldtype: "Link",
			options: "Company",
			default: frappe.defaults.get_user_default("Company"),
			reqd: 1,
		},
		{
			fieldname: "month",
			label: __("Month"),
			fieldtype: "Select",
			options:
				"\nJanuary\nFebruary\nMarch\nApril\nMay\nJune\nJuly\nAugust\nSeptember\nOctober\nNovember\nDecember",
			default: [
				"January",
				"February",
				"March",
				"April",
				"May",
				"June",
				"July",
				"August",
				"September",
				"October",
				"November",
				"December",
			][frappe.datetime.str_to_obj(frappe.datetime.get_today()).getMonth()],
			reqd: 1,
		},
		{
			fieldname: "year",
			label: __("Year"),
			fieldtype: "Data",
			default: String(frappe.datetime.str_to_obj(frappe.datetime.get_today()).getFullYear()),
			reqd: 1,
		},
		{
			fieldname: "department",
			label: __("Department"),
			fieldtype: "Link",
			options: "Department",
		},
		{
			fieldname: "designation",
			label: __("Designation"),
			fieldtype: "Link",
			options: "Designation",
		},
		{
			fieldname: "employee",
			label: __("Employee"),
			fieldtype: "Link",
			options: "Employee",
		},
		{
			fieldname: "docstatus",
			label: __("Document Status"),
			fieldtype: "Select",
			options: "Submitted\nDraft\nCancelled\nAll",
			default: "Submitted",
		},
		{
			fieldname: "group_by_department",
			label: __("Group by Department"),
			fieldtype: "Check",
			default: 1,
		},
		{
			fieldname: "letter_head",
			label: __("Letter Head"),
			fieldtype: "Link",
			options: "Letter Head",
			// Prefer plain letter head without doc Jinja (SAH Exports uses doc.posting_date)
			default: "SAH Enterprise",
		},
	],

	formatter(value, row, column, data, default_formatter) {
		if (!data) {
			return default_formatter(value, row, column, data);
		}

		// Department header: show label only once (first column), blank elsewhere
		if (data.is_department_header) {
			if (column.fieldname === "s_no") {
				return `<span style="font-weight:700;color:#000;">${frappe.utils.escape_html(
					data.department_label || ""
				)}</span>`;
			}
			return "";
		}

		if (column.fieldtype === "Currency" && value !== undefined && value !== null && value !== "") {
			value = format_number(value, null, 0);
		} else if (column.fieldtype === "Float" && value !== undefined && value !== null && value !== "") {
			value = format_number(value, null, 0);
		} else {
			value = default_formatter(value, row, column, data);
		}

		if (data.is_total_row || data.is_grand_total) {
			return `<b style="color:#000;">${value}</b>`;
		}

		if (column.fieldname === "employee_signature") {
			return "";
		}

		return value;
	},
};
