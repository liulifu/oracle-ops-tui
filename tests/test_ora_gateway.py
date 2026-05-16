import unittest

from ora_ops_tui.ora_gateway import _int, _is_sqlplus_command, connection_profiles, probe_menu, script_choices


class OraGatewayTest(unittest.TestCase):
    def test_probe_menu_exposes_troubleshooting_shortcuts(self) -> None:
        keys = {item["key"] for item in probe_menu()}

        self.assertTrue({"a", "b", "w", "l", "s", "u", "r", "p", "q"}.issubset(keys))

    def test_sqlplus_command_detection(self) -> None:
        self.assertTrue(_is_sqlplus_command("show pdbs"))
        self.assertTrue(_is_sqlplus_command("desc dba_users"))
        self.assertFalse(_is_sqlplus_command("select 1 from dual"))

    def test_int_accepts_decimal_stats(self) -> None:
        self.assertEqual(_int("12.4"), 12)

    def test_int_falls_back_to_zero(self) -> None:
        self.assertEqual(_int(""), 0)

    def test_connection_profiles_include_default_docker(self) -> None:
        ids = {item["value"] for item in connection_profiles()}

        self.assertIn("local-oracle", ids)

    def test_script_choices_include_sample_script(self) -> None:
        scripts = {item["value"] for item in script_choices()}

        self.assertIn("activity_top.sql", scripts)


if __name__ == "__main__":
    unittest.main()
