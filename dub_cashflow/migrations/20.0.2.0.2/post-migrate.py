STORED_CODE_COLUMNS = (
    ("cashflow_config", "action_code"),
    ("cashflow_config", "name_code"),
    ("cashflow_config_line", "python_code"),
)


def migrate(cr, version):
    """Rewrite get_param calls in the Python code stored on cashflow configs.

    Odoo 20 removed ir.config_parameter.get_param; get_str returns the same
    string value. The configs shipped as data are noupdate and users can edit
    the code, so the stored code is rewritten here instead of reloaded.
    """
    for table, column in STORED_CODE_COLUMNS:
        cr.execute(
            f"""
            UPDATE {table}
               SET {column} = replace({column}, '.get_param(', '.get_str(')
             WHERE {column} LIKE '%%.get_param(%%'
            """
        )
