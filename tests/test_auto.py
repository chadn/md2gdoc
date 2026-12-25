"""`auto` (PT-051): the schedule's grammar, a crontab line as launchd's dictionaries, the plist, the commands against
a fake scheduler, and the unattended run against the fake Drive. No test runs `launchctl` or writes under
~/Library/LaunchAgents: the scheduler each one passes holds a temporary folder and a `launchctl` that records."""

import datetime
import io
import json
import os
import plistlib
import shlex
import sys
import types
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from md2gdoc import (  # noqa: E402
    AUTO_FILE, AUTO_LOG, AUTO_MOST, AUTO_OUT, AUTO_PREFIX, AUTO_TAIL, AUTO_WAITS, AUTO_WHEN, EXIT_CONFLICT, EXIT_ERROR,
    EXIT_OK, REFRESH_WAIT, SCOPE_URL, Scheduler, auto_by_hand, auto_env, auto_label, auto_path, auto_plist,
    auto_program, cron_dicts, cron_either, cron_sets, last_run, main, next_run, state_path, when_to_cron,
)
from test_cli import FakeDrive, _WithDoc  # noqa: E402
import md2gdoc  # noqa: E402

# Release A's paths, which every state of rules 1 takes until its take-over (PD-005, R9). This module holds them with
# md2gdoc.TAKE_OVER off for its run, so `init` makes a state of rules 1, as every md2gdoc before release B made one,
# and no command takes it over; tests/test_release_b.py `SwitchedOn` holds every command with the switch on.
RELEASE_A = patch.object(md2gdoc, "TAKE_OVER", False)


def setUpModule():
    RELEASE_A.start()


def tearDownModule():
    RELEASE_A.stop()


# The table of chadkit/work/PT-051.md, One crontab line as a launchd schedule: English, crontab, dictionaries.
TABLE = (("daily 3am", "0 3 * * *", 1), ("every day at 3:30pm", "30 15 * * *", 1), ("hourly", "0 * * * *", 1),
         ("every 2 hours", "0 */2 * * *", 12), ("every 15 minutes", "*/15 * * * *", 4),
         ("weekdays 9am", "0 9 * * 1-5", 5), ("mon,thu 6pm", "0 18 * * 1,4", 2))


def refusal(fn, *args) -> str:
    """The message a refusal exits with."""
    try:
        fn(*args)
    except SystemExit as e:
        assert isinstance(e.code, str), e.code
        return e.code
    raise AssertionError(f"{args} was not refused")


class When(unittest.TestCase):
    """WHEN: a crontab line as given, or one of the English forms as a crontab line; anything else is refused."""

    def test_each_form_of_the_table_is_its_crontab_line(self):
        for english, cron, _ in TABLE:
            self.assertEqual(when_to_cron(english), cron, english)
            self.assertEqual(when_to_cron(cron), cron)

    def test_the_other_spellings_of_the_forms(self):
        for english, cron in (("Daily 3AM", "0 3 * * *"), ("daily at 15:30", "30 15 * * *"),
                              ("every day 12am", "0 0 * * *"), ("daily 12pm", "0 12 * * *"),
                              ("daily 12:05am", "5 0 * * *"), ("every hour", "0 * * * *"),
                              ("weekends 10am", "0 10 * * 0,6"), ("Thu, Mon at 6pm", "0 18 * * 1,4"),
                              ("sunday,saturday 7:15am", "15 7 * * 0,6"), ("every 30 minutes", "*/30 * * * *"),
                              ("every 12 hours", "0 */12 * * *"), ("  0   3 * *   * ", "0 3 * * *")):
            self.assertEqual(when_to_cron(english), cron, english)

    def test_an_unknown_phrase_is_refused_with_the_forms_listed(self):
        for phrase in ("tomorrow", "every other tuesday", "at dawn", "daily", "3am", "noon daily", ""):
            message = refusal(when_to_cron, phrase)
            self.assertIn(f"does not read {phrase!r} as a schedule", message)
            for form in ("`daily 3am`", "`every day at 3:30pm`", "`weekdays 9am`", "`mon,thu 6pm`", "`hourly`",
                         "`every 2 hours`", "`every 15 minutes`", "`0 3 * * *`"):
                self.assertIn(form, message, phrase)

    def test_each_refusal_says_why(self):
        for phrase, why in (("every 7 minutes", "divides 60"), ("every 1 minutes", "divides 60"),
                            ("every 5 hours", "divides 24"), ("every 24 hours", "2 to 12"),
                            ("daily 3", "a time is"), ("daily 3:5pm", "a time is"), ("daily 13pm", "no such time"),
                            ("daily 24:00", "no such time"), ("daily 3:60am", "no such time"),
                            ("funday 3am", "a day is"), ("mon,funday 3am", "a day is"),
                            ("@daily", "no `@daily`"), ("@reboot", "no `@daily`")):
            self.assertIn(why, refusal(when_to_cron, phrase), phrase)

    def test_a_crontab_line_takes_the_names_crontab_5_allows(self):
        # crontab(5): the first three letters of a day or a month, any case; "Ranges or lists of names are not allowed"
        for line, sets in (("0 3 * * mon", [[0], [3], None, None, [1]]), ("0 3 * * SUN", [[0], [3], None, None, [0]]),
                           ("0 3 1 Jan *", [[0], [3], [1], [1], None]), ("5 4 * dec sat", [[5], [4], None, [12], [6]])):
            self.assertEqual(when_to_cron(line), line.lower())
            self.assertEqual(cron_sets(when_to_cron(line)), sets, line)
        self.assertEqual(cron_dicts("0 3 * * mon"), [{"Minute": 0, "Hour": 3, "Weekday": 1}])
        self.assertEqual(next_run("0 3 * * mon", datetime.datetime(2026, 12, 2, 21, 30)),
                         datetime.datetime(2026, 12, 7, 3, 0))
        for line in ("0 3 * * mon-fri", "0 3 * * mon,thu", "0 3 * jan-mar *", "0 3 * * monday", "0 3 * mon *",
                     "0 3 * * jan", "0 jan * * *", "0 3 mon * *"):
            self.assertIn("is not `*`, a number", refusal(when_to_cron, line), line)
        self.assertIn("a name is the whole field", refusal(when_to_cron, "0 3 * * mon-fri"))

    def test_a_crontab_line_outside_crontabs_own_rule_is_refused(self):
        for line, why in (("60 3 * * *", "outside 0 to 59"), ("0 24 * * *", "outside 0 to 23"),
                          ("0 3 0 * *", "outside 1 to 31"), ("0 3 * 13 *", "outside 1 to 12"),
                          ("0 3 * * 8", "outside 0 to 7"), ("*/0 * * * *", "step of 0"),
                          ("5/15 * * * *", "a step follows"), ("0 5-1 * * *", "high to low"),
                          ("0 3 * * 1-", "is not `*`"), ("0 3 * * ,", "is not `*`")):
            self.assertIn(why, refusal(when_to_cron, line), line)
        self.assertIn("has 4", refusal(cron_sets, "0 3 * *"))

    def test_the_fields_as_sets(self):
        self.assertEqual(cron_sets("0 3 * * *"), [[0], [3], None, None, None])
        self.assertEqual(cron_sets("*/15 0-23/2 1,15 * 5-7"),
                         [[0, 15, 30, 45], list(range(0, 24, 2)), [1, 15], None, [0, 5, 6]])  # weekday 7 is 0
        self.assertEqual(cron_sets("0-59 0-23 1-31 1-12 0-6"), [None] * 5)  # a whole range is any value
        self.assertEqual(cron_sets("0 0 * * 1-7"), [[0], [0], None, None, None])

    def test_either_day_field_matches_when_neither_is_written_as_a_star(self):
        # crontab(5), Note: "If both fields are restricted (ie, are not *), the command will be run when either
        # field matches the current time."
        for line, either in (("0 0 1-31 * 1", True), ("0 0 13 * 5", True), ("0 0 1 * 0-6", True),
                             ("0 0 * * 1", False), ("0 0 1 * *", False), ("0 0 * * *", False)):
            self.assertEqual(cron_either(line), either, line)

    def test_a_day_field_that_begins_with_a_star_is_a_star_to_cron(self):
        # Vixie cron's entry.c sets DOM_STAR and DOW_STAR on the field's first character, so `*/2` is a star there
        for line in ("0 0 */2 * 1", "0 0 1 * */2", "0 0 */2 * */2", "0 0 *,5 * 1", "0 0 */1 * 1"):
            self.assertFalse(cron_either(line), line)
        now = datetime.datetime(2026, 12, 2, 21, 30)  # a Wednesday
        # both must match: the next Monday of an odd day, the next 2nd that is a Sunday, Tuesday, Thursday or Saturday
        self.assertEqual(next_run("0 0 */2 * 1", now), datetime.datetime(2026, 12, 7, 0, 0))
        self.assertEqual(next_run("0 0 2 * */2", now), datetime.datetime(2027, 1, 2, 0, 0))
        self.assertEqual(next_run("0 0 */1 * 1", now), datetime.datetime(2026, 12, 7, 0, 0))

    def test_a_step_larger_than_the_fields_range_is_refused(self):
        # cron takes `*/70` as minute 0 alone, which nobody who writes it means
        for line, field in (("*/70 3 * * *", "minute"), ("*/60 * * * *", "minute"), ("0 */24 * * *", "hour"),
                            ("0 0-10/24 * * *", "hour"), ("0 0 */31 * *", "day of month"), ("0 0 1 */12 *", "month"),
                            ("0 0 * * */8", "day of week")):
            message = refusal(when_to_cron, line)
            self.assertIn(f"the {field} field's", message, line)
            self.assertIn("has a step larger than the field's range", message, line)
        self.assertIn("0 to 59; a step is at most 59", refusal(when_to_cron, "*/70 3 * * *"))
        self.assertEqual(cron_sets("*/59 */23 */30 */11 *"), [[0, 59], [0, 23], [1, 31], [1, 12], None])
        self.assertEqual(cron_sets("0 0 * * */7"), [[0], [0], None, None, [0]])  # 0 and 7, both Sunday


class Dicts(unittest.TestCase):
    """One crontab line as launchd's StartCalendarInterval."""

    def test_each_form_of_the_table_has_its_dictionaries(self):
        for english, cron, count in TABLE:
            self.assertEqual(len(cron_dicts(cron)), count, english)
        self.assertEqual(cron_dicts("0 3 * * *"), [{"Minute": 0, "Hour": 3}])
        self.assertEqual(list(cron_dicts("0 3 * * *")[0]), ["Minute", "Hour"])  # crontab's order
        self.assertEqual(cron_dicts("0 * * * *"), [{"Minute": 0}])
        self.assertEqual(cron_dicts("0 */2 * * *"), [{"Minute": 0, "Hour": hour} for hour in range(0, 24, 2)])
        self.assertEqual(cron_dicts("*/15 * * * *"), [{"Minute": minute} for minute in (0, 15, 30, 45)])
        self.assertEqual(cron_dicts("0 9 * * 1-5"), [{"Minute": 0, "Hour": 9, "Weekday": day} for day in range(1, 6)])
        self.assertEqual(cron_dicts("0 18 * * 1,4"), [{"Minute": 0, "Hour": 18, "Weekday": 1},
                                                      {"Minute": 0, "Hour": 18, "Weekday": 4}])
        self.assertEqual(cron_dicts("30 6 1 1,7 *"), [{"Minute": 30, "Hour": 6, "Day": 1, "Month": 1},
                                                      {"Minute": 30, "Hour": 6, "Day": 1, "Month": 7}])
        self.assertEqual(cron_dicts("0 3 * * 7"), [{"Minute": 0, "Hour": 3, "Weekday": 0}])

    def test_the_most_frequent_form_and_the_largest_line_let_through(self):
        self.assertEqual(len(cron_dicts(when_to_cron("every 2 minutes"))), 30)
        self.assertEqual(len(cron_dicts("*/5 9-17 * * 1-5")), 540)
        self.assertEqual(len(cron_dicts("1-50 0-11 * * *")), AUTO_MOST)

    def test_what_is_refused_on_macos(self):
        # every minute, whatever the other fields: `* 0-22 * * *` would be 23 dictionaries and 1380 runs a day
        for line in ("* * * * *", "*/1 0-23 * * *", "* 0-22 * * *", "* 9-17 * * 1-5", "* 9-10 * * *", "0-59 3 * * *",
                     "0-29,30-59 3 1 1 *"):
            self.assertIn("every minute", refusal(cron_dicts, line), line)
        self.assertIn("a day of the month and a day of the week", refusal(cron_dicts, "0 3 1 * 1"))
        # a whole range is still a day field that is not `*`: cron runs `0 0 1-31 * 1` every day, not on Mondays
        self.assertIn("a day of the month and a day of the week", refusal(cron_dicts, "0 0 1-31 * 1"))
        self.assertIn("a day of the month and a day of the week", refusal(cron_dicts, "0 0 1 * 0-6"))
        self.assertEqual(cron_dicts("0 0 1-31 * *"), [{"Minute": 0, "Hour": 0}])
        self.assertEqual(cron_dicts("0 0 * * 0-6"), [{"Minute": 0, "Hour": 0}])
        # a step of `*` in one day field: cron runs it when both match, a launchd dictionary when either does
        for line in ("0 0 */2 * 1", "0 0 1 * */2", "0 0 */2 * */2", "0 0 */2,5 * 1"):
            message = refusal(cron_dicts, line)
            self.assertIn("cron starts a run only when both match", message, line)
            self.assertNotIn("when either matches;", message, line)
        # a step of 1 is every day, so one day field is left and launchd holds it
        self.assertEqual(cron_dicts("0 0 */1 * 1"), [{"Minute": 0, "Hour": 0, "Weekday": 1}])
        self.assertEqual(cron_dicts("0 0 *,5 * 1"), [{"Minute": 0, "Hour": 0, "Weekday": 1}])
        self.assertEqual(cron_dicts("0 0 13 * */1"), [{"Minute": 0, "Hour": 0, "Day": 13}])
        self.assertEqual(len(cron_dicts("0 0 */2 * *")), 16)
        message = refusal(cron_dicts, "1-59 1-23 1-30 1-11 *")
        self.assertIn("447810 entries in a launchd schedule", message)
        self.assertIn("at most 600", message)
        self.assertIn("660 entries", refusal(cron_dicts, "1-55 0-11 * * *"))

    def test_the_next_run(self):
        now = datetime.datetime(2026, 12, 2, 21, 30)  # a Wednesday
        for cron, at in (("0 3 * * *", (2026, 12, 3, 3, 0)), ("45 21 * * *", (2026, 12, 2, 21, 45)),
                         ("30 21 * * *", (2026, 12, 3, 21, 30)), ("*/15 * * * *", (2026, 12, 2, 21, 45)),
                         ("0 9 * * 1-5", (2026, 12, 3, 9, 0)), ("0 18 * * 1,4", (2026, 12, 3, 18, 0)),
                         ("0 9 * * 0", (2026, 12, 6, 9, 0)), ("0 0 1 1 *", (2027, 1, 1, 0, 0)),
                         ("0 0 29 2 *", (2028, 2, 29, 0, 0)), ("0 0 13 * 5", (2026, 12, 4, 0, 0))):  # either, as cron
            self.assertEqual(next_run(cron, now), datetime.datetime(*at), cron)
        self.assertIsNone(next_run("0 0 31 2 *", now))
        # both day fields restricted, one to its whole range: every day, as cron(8) runs it, never Mondays alone
        self.assertEqual(next_run("0 0 1-31 * 1", now), datetime.datetime(2026, 12, 3, 0, 0))
        self.assertEqual(next_run("0 0 13 * 0-7", now), datetime.datetime(2026, 12, 3, 0, 0))
        self.assertEqual(next_run("0 0 * * 1", now), datetime.datetime(2026, 12, 7, 0, 0))  # a star: Mondays
        self.assertEqual(next_run("0 0 13 * *", now), datetime.datetime(2026, 12, 13, 0, 0))


class Plist(unittest.TestCase):
    """The launchd agent's content, read back through plistlib, and what it runs."""

    def setUp(self):
        self.tmp = tempfile_dir(self)
        self.full = self.tmp / "My Tasks (2026).md"
        self.uv = str(self.tmp / "bin" / "uv")
        self.script = self.tmp / "src" / "md2gdoc.py"

    def plist(self, cron="0 3 * * *", environ=None, account=None):
        environ = {"UV": self.uv} if environ is None else environ
        program = auto_program(environ, str(self.tmp / "python"), self.script)
        command = program + ["auto", "My Tasks (2026).md", "--run", *(["--account", account] if account else [])]
        made = auto_plist(auto_label(self.full), self.full, cron, command, auto_env(environ, program),
                          str(self.tmp), str(self.tmp / "cfg" / "default" / AUTO_OUT))
        return plistlib.loads(plistlib.dumps(made, sort_keys=False))

    def test_the_label_is_the_prefix_the_files_name_and_a_hash_of_its_path(self):
        label = auto_label(self.full)
        self.assertRegex(label, r"^md2gdoc\.auto\.MyTasks2026\.[0-9a-f]{8}$")
        self.assertTrue(label.startswith(AUTO_PREFIX))
        self.assertNotEqual(label, auto_label(self.tmp / "other" / "My Tasks (2026).md"))  # one name, two folders
        self.assertEqual(auto_label(self.full), label)
        self.assertRegex(auto_label(self.tmp / "???.md"), r"^md2gdoc\.auto\.file\.[0-9a-f]{8}$")

    def test_the_program_is_absolute_the_environment_and_the_markers_are_set(self):
        plist = self.plist(account="work", environ={"UV": self.uv, "MD2GDOC_CONFIG_DIR": str(self.tmp / "cfg"),
                                                    "XDG_CONFIG_HOME": str(self.tmp / "xdg"), "HOME": "/nobody"})
        self.assertEqual(plist["Label"], auto_label(self.full))
        self.assertEqual(plist["ProgramArguments"], [self.uv, "run", "--script", str(self.script), "auto",
                                                     "My Tasks (2026).md", "--run", "--account", "work"])
        for part in plist["ProgramArguments"][:4:3]:  # the program and the script; the file is as it was typed
            self.assertTrue(os.path.isabs(part), part)
        self.assertEqual(plist["WorkingDirectory"], str(self.tmp))
        self.assertEqual(plist["EnvironmentVariables"], {
            "PATH": f"{self.tmp / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin", "MD2GDOC_CONFIG_DIR": str(self.tmp / "cfg"),
            "XDG_CONFIG_HOME": str(self.tmp / "xdg"), AUTO_FILE: str(self.full), AUTO_WHEN: "0 3 * * *"})
        self.assertEqual((AUTO_FILE, AUTO_WHEN), ("MD2GDOC_AUTO_FILE", "MD2GDOC_AUTO_WHEN"))
        self.assertEqual(plist["StartCalendarInterval"], {"Minute": 0, "Hour": 3})
        self.assertEqual(plist["StandardOutPath"], plist["StandardErrorPath"])
        self.assertTrue(plist["StandardOutPath"].endswith(AUTO_OUT))
        for key in ("RunAtLoad", "StartInterval", "KeepAlive"):
            self.assertNotIn(key, plist)

    def test_several_run_times_are_an_array_of_dictionaries(self):
        self.assertEqual(self.plist("*/15 * * * *")["StartCalendarInterval"],
                         [{"Minute": minute} for minute in (0, 15, 30, 45)])
        self.assertEqual(len(self.plist("0 9 * * 1-5")["StartCalendarInterval"]), 5)

    def test_without_uv_the_interpreter_runs_the_script_and_no_path_is_set(self):
        plist = self.plist(environ={})
        self.assertEqual(plist["ProgramArguments"][:2], [str(self.tmp / "python"), str(self.script)])
        self.assertEqual(sorted(plist["EnvironmentVariables"]), [AUTO_FILE, AUTO_WHEN])

    def test_a_relative_program_or_one_in_uvs_cache_is_refused(self):
        cache = Path.home() / ".cache" / "uv" / "environments-v2" / "x" / "bin" / "python"
        for environ, executable in (({}, "python3"), ({"UV": "uv"}, str(self.tmp / "python")), ({}, str(cache)),
                                    ({}, ""), ({"UV_CACHE_DIR": str(self.tmp / "c")}, str(self.tmp / "c" / "py")),
                                    ({"XDG_CACHE_HOME": str(self.tmp)}, str(self.tmp / "uv" / "py"))):
            self.assertIn("auto cannot schedule", refusal(auto_program, environ, executable, self.script))
        self.assertIn("auto cannot schedule", refusal(auto_program, {}, str(self.tmp / "python"),
                                                      cache.parent / "md2gdoc.py"))


def tempfile_dir(case: unittest.TestCase) -> Path:
    import tempfile

    tmp = tempfile.TemporaryDirectory()
    case.addCleanup(tmp.cleanup)
    return Path(tmp.name).resolve()


class FakeLaunchctl:
    """`launchctl` as the scheduler calls it: the calls recorded, the loaded labels kept, an exit code per verb on
    demand. Its text is what the real one's is to md2gdoc, nothing, but for `error CODE`."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.loaded: set[str] = set()
        self.fail: dict[str, int | list[int]] = {}
        self.linger = 0  # how many more `print`s say a label is loaded after its bootout
        self.leaving: dict[str, int] = {}
        self.seen = None  # called with each call's arguments, before the call acts

    def __call__(self, *args):
        self.calls.append(args)
        verb = args[0]
        if self.seen:
            self.seen(args)
        if verb == "error":
            return 0, f"{args[1]}: Input/output error\n"
        if verb in self.fail:  # a code fails every call, a list of codes one call each
            code = self.fail[verb].pop(0) if isinstance(self.fail[verb], list) else self.fail[verb]
            if not self.fail[verb]:
                del self.fail[verb]
            if code:
                return code, "text no caller reads"
        if verb == "print":
            label = args[1].split("/")[-1]
            if label in self.leaving:
                self.leaving[label] -= 1
                if self.leaving[label] < 0:
                    del self.leaving[label]
                    self.loaded.discard(label)
            return (0 if label in self.loaded else 113), "state = running, and more nobody reads"
        if verb == "bootstrap":
            self.loaded.add(Path(args[2]).name[:-len(".plist")])
        elif verb == "bootout" and self.linger:
            self.leaving[args[1].split("/")[-1]] = self.linger
        elif verb == "bootout":
            self.loaded.discard(args[1].split("/")[-1])
        else:
            raise AssertionError(f"auto must not call launchctl {verb}")
        return 0, ""

    def verbs(self) -> list[str]:
        return [call[0] for call in self.calls]


class _Auto(_WithDoc):
    """A synced file, a config directory and a scheduler, all in the temporary folder."""

    platform = "darwin"

    def setUp(self):
        super().setUp()
        self.tmp_path = Path(self.tmp.name).resolve()
        self.md = self.tmp_path / "tasks.md"
        self.cfg = self.tmp_path / "cfg"
        self.agents = self.tmp_path / "LaunchAgents"
        self.launchctl = FakeLaunchctl()
        self.sched = Scheduler(platform=self.platform, folder=self.agents, launchctl=self.launchctl, uid=501,
                               sleep=lambda seconds: None)
        self.logins: list[bool] = []
        env = patch.dict(os.environ, {"MD2GDOC_CONFIG_DIR": str(self.cfg)})
        env.start()
        self.addCleanup(env.stop)
        for key in ("UV", "UV_CACHE_DIR", "XDG_CACHE_HOME", "XDG_CONFIG_HOME", "MD2GDOC_ACCOUNT"):
            os.environ.pop(key, None)
        exe = patch.object(sys, "executable", str(self.tmp_path / "python"))  # absolute on every platform
        exe.start()
        self.addCleanup(exe.stop)
        self.run_cmd("init", str(self.md))
        self.drive.calls.clear()
        self.label = auto_label(self.md)
        self.plist = self.agents / f"{self.label}.plist"
        self.log = self.cfg / "default" / AUTO_LOG

    def drive_for(self, account, scope, login=True):
        self.logins.append(login)
        return self.drive

    def auto(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main(["auto", *argv], drive=self.drive_for, scheduler=lambda: self.sched)
        return code, out.getvalue(), err.getvalue()

    def auto_json(self, *argv):
        code, out, err = self.auto(*argv, "--json")
        self.assertEqual((err, out.count("\n")), ("", 1), out)
        obj = json.loads(out)
        self.assertEqual((obj["exit"], obj["command"]), (code, "auto"))
        return code, obj

    def edit_local(self, old, new):
        self.md.write_text(self.md.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")

    def in_folder(self, folder: Path) -> None:
        """Run the rest of the test from that folder, as a FILE typed without its folder needs; left in tearDown,
        before the temporary folder is removed, since Windows removes no folder a process stands in."""
        self.before = os.getcwd()
        os.chdir(folder)

    def tearDown(self):
        if hasattr(self, "before"):
            os.chdir(self.before)
        super().tearDown()

    def read_plist(self) -> dict:
        with open(self.plist, "rb") as f:
            return plistlib.load(f)

    def logged(self) -> list[dict]:
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]


class Install(_Auto):
    """`auto FILE WHEN`, `auto FILE`, `auto FILE --off` and `auto --list` on macOS, through the fake."""

    def test_install_writes_the_plist_and_loads_it(self):
        code, out, err = self.auto(str(self.md), "daily 3am")
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn(f"scheduled {self.md}: 0 3 * * *, next ", out)
        self.assertIn(str(self.plist), out)
        self.assertIn(str(self.log), out)
        self.assertEqual(self.launchctl.calls, [("print", f"gui/501/{self.label}"),
                                                ("bootstrap", "gui/501", str(self.plist))])
        with open(self.plist, "rb") as f:
            plist = plistlib.load(f)
        self.assertEqual(plist["Label"], self.label)
        self.assertEqual(plist["ProgramArguments"], [sys.executable, str(ROOT / "md2gdoc.py"), "auto", str(self.md),
                                                     "--run"])
        self.assertEqual(plist["WorkingDirectory"], os.getcwd())
        self.assertEqual(plist["EnvironmentVariables"], {"MD2GDOC_CONFIG_DIR": str(self.cfg),
                                                         AUTO_FILE: str(self.md), AUTO_WHEN: "0 3 * * *"})
        self.assertEqual(plist["StartCalendarInterval"], {"Minute": 0, "Hour": 3})
        self.assertEqual(plist["StandardOutPath"], str(self.cfg / "default" / AUTO_OUT))
        self.assertTrue((self.cfg / "default").is_dir())  # for launchd's output file
        if os.name != "nt":
            self.assertEqual(self.plist.stat().st_mode & 0o022, 0)  # no group or world write
        self.assertEqual(self.drive.calls, [])  # installing a schedule is not a sync

    def test_the_account_is_spelled_out_from_the_flag_or_the_variable(self):
        self.auto(str(self.md), "hourly", "--account", "work")
        with open(self.plist, "rb") as f:
            plist = plistlib.load(f)
        self.assertEqual(plist["ProgramArguments"][-2:], ["--account", "work"])
        self.assertEqual(plist["StandardOutPath"], str(self.cfg / "work" / AUTO_OUT))
        with patch.dict(os.environ, {"MD2GDOC_ACCOUNT": "other", "UV": str(self.tmp_path / "bin" / "uv")}):
            self.auto(str(self.md), "hourly")
        with open(self.plist, "rb") as f:
            plist = plistlib.load(f)
        self.assertEqual(plist["ProgramArguments"], [str(self.tmp_path / "bin" / "uv"), "run", "--script",
                                                     str(ROOT / "md2gdoc.py"), "auto", str(self.md), "--run",
                                                     "--account", "other"])
        self.assertEqual(plist["EnvironmentVariables"]["PATH"],
                         f"{self.tmp_path / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin")

    def test_a_second_install_replaces_the_first(self):
        self.auto(str(self.md), "daily 3am")
        self.launchctl.calls.clear()
        code, out, _ = self.auto(str(self.md), "*/15 * * * *")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(self.launchctl.calls, [
            ("print", f"gui/501/{self.label}"), ("bootout", f"gui/501/{self.label}"),
            ("print", f"gui/501/{self.label}"), ("bootstrap", "gui/501", str(self.plist))])
        with open(self.plist, "rb") as f:
            plist = plistlib.load(f)
        self.assertEqual(len(plist["StartCalendarInterval"]), 4)
        self.assertEqual(plist["EnvironmentVariables"][AUTO_WHEN], "*/15 * * * *")
        self.assertEqual(len(list(self.agents.iterdir())), 1)

    def test_show_names_the_schedule_and_that_no_run_is_logged(self):
        code, out, _ = self.auto(str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn(f"{self.md}: no schedule", out)
        self.auto(str(self.md), "weekdays 9am")
        self.launchctl.calls.clear()
        code, out, _ = self.auto(str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn(f"{self.md}: 0 9 * * 1-5, next ", out)
        self.assertNotIn("not loaded", out)
        self.assertIn(f"no run of it in {self.log}", out)
        self.assertEqual(self.launchctl.verbs(), ["print"])
        self.launchctl.loaded.clear()  # as after a bootout by hand
        code, out, _ = self.auto(str(self.md))
        self.assertIn(f"not loaded, so it does not run: `launchctl bootstrap gui/501 {self.plist}`", out)

    def test_off_unloads_and_removes_the_plist(self):
        self.auto(str(self.md), "daily 3am")
        self.launchctl.calls.clear()
        code, out, _ = self.auto(str(self.md), "--off")
        self.assertEqual(code, EXIT_OK)
        self.assertIn(f"removed {self.md}'s schedule, 0 3 * * *", out)
        self.assertEqual(self.launchctl.calls, [("print", f"gui/501/{self.label}"),
                                                ("bootout", f"gui/501/{self.label}"),
                                                ("print", f"gui/501/{self.label}")])
        self.assertFalse(self.plist.exists())
        self.launchctl.calls.clear()
        code, out, _ = self.auto(str(self.md), "--off")
        self.assertEqual((code, self.launchctl.calls), (EXIT_OK, [("print", f"gui/501/{self.label}")]))
        self.assertIn("no schedule to remove", out)

    def test_off_unloads_a_job_whose_plist_is_gone(self):
        self.auto(str(self.md), "daily 3am")
        self.plist.unlink()  # removed by hand, the job left loaded
        self.launchctl.calls.clear()
        code, out, _ = self.auto(str(self.md), "--off", "--dry-run")
        self.assertIn("no schedule to remove", out)  # a dry run asks launchd nothing
        self.assertEqual((self.launchctl.calls, self.launchctl.loaded), ([], {self.label}))
        code, out, _ = self.auto(str(self.md), "--off")
        self.assertEqual(code, EXIT_OK)
        self.assertIn(f"unloaded {self.md}'s schedule, {self.label}, which was loaded with its plist", out)
        self.assertNotIn("no schedule to remove", out)
        self.assertEqual(self.launchctl.verbs(), ["print", "print", "bootout", "print"])
        self.assertEqual(self.launchctl.loaded, set())
        self.launchctl.loaded.add(self.label)
        code, obj = self.auto_json(str(self.md), "--off")
        self.assertEqual((code, obj["reason"], obj["removed"], obj["label"]),
                         (EXIT_OK, "unscheduled", True, self.label))
        self.assertEqual(self.launchctl.loaded, set())

    def test_the_wait_after_a_bootout_is_five_seconds_then_a_refusal(self):
        sleeps: list[float] = []
        self.sched.sleep = sleeps.append
        self.auto(str(self.md), "daily 3am")
        self.launchctl.linger = 3  # gone at the fourth look
        code, _, _ = self.auto(str(self.md), "hourly")
        self.assertEqual((code, sleeps, self.launchctl.loaded), (EXIT_OK, [0.1] * 3, {self.label}))
        before = self.plist.read_bytes()
        self.launchctl.linger = 10 ** 6  # never gone
        for argv, end in (((str(self.md), "--off"), f"; {self.plist} is left in place, the schedule is not removed"),
                          ((str(self.md), "daily 3am"), "; the schedule that was there before is unchanged and "
                                                        "loaded")):
            sleeps.clear()
            self.launchctl.calls.clear()
            with self.assertRaises(SystemExit) as e:
                self.auto(*argv)
            self.assertEqual(e.exception.code, f"md2gdoc: {self.label} is still loaded 5 seconds after `launchctl "
                                               f"bootout gui/501/{self.label}` returned{end}")
            self.assertEqual((AUTO_WAITS, sleeps), (50, [0.1] * 50))
            self.assertEqual(self.launchctl.verbs()[:53], ["print", "bootout"] + ["print"] * 51)
            self.assertNotIn("bootstrap", self.launchctl.verbs())
            self.assertEqual((self.plist.read_bytes(), self.launchctl.loaded), (before, {self.label}), argv)
            self.assertEqual([path.name for path in self.agents.iterdir()], [self.plist.name])
        code, obj = self.auto_json(str(self.md), "--off")
        self.assertEqual((code, obj["reason"]), (EXIT_ERROR, "error"))
        self.assertIn("is left in place", obj["message"])

    def test_a_schedule_whose_marker_names_another_file_is_left_alone(self):
        # two paths of one label, which eight hex digits of a hash allow
        self.auto(str(self.md), "daily 3am")
        plist = self.read_plist()
        other = str(self.tmp_path / "elsewhere" / "tasks.md")
        plist["EnvironmentVariables"][AUTO_FILE] = other
        self.plist.write_bytes(plistlib.dumps(plist, sort_keys=False))
        before = self.plist.read_bytes()
        self.launchctl.calls.clear()
        for argv in ((str(self.md), "hourly"), (str(self.md), "--off"), (str(self.md), "hourly", "--dry-run"),
                     (str(self.md), "--off", "--dry-run")):
            with self.assertRaises(SystemExit) as e:
                self.auto(*argv)
            self.assertEqual(e.exception.code, f"md2gdoc: {self.plist} is the schedule of {other}, not of {self.md}: "
                                               f"the two paths have one label, {self.label}; auto leaves it alone")
        self.assertEqual((self.plist.read_bytes(), self.launchctl.calls, self.launchctl.loaded),
                         (before, [], {self.label}))

    def test_a_when_given_with_no_file_is_refused(self):
        self.in_folder(self.tmp_path)
        for argv in (["daily 3am"], ["0 3 * * *"], ["hourly"], ["Every 2 Hours", "--dry-run"], ["hourly", "--off"],
                     ["daily 3am", "--run"]):
            with self.assertRaises(SystemExit) as e:
                self.auto(*argv)
            self.assertIn(f"auto needs FILE before WHEN: {argv[0]!r} is a schedule and no file of that name exists",
                          e.exception.code)
        self.assertIn("`auto FILE 'daily 3am'` installs it", refusal(self.auto, "daily 3am"))
        code, obj = self.auto_json("daily 3am")
        self.assertEqual((code, obj["reason"]), (EXIT_ERROR, "error"))
        self.assertEqual((self.launchctl.calls, self.log.exists(), self.logins), ([], False, []))
        # a file that is gone and is no schedule is still shown, and a file of a schedule's name is a file
        code, out, _ = self.auto("gone.md")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("gone.md: no schedule", out)
        (self.tmp_path / "hourly").write_text("# x\n", encoding="utf-8")
        code, out, _ = self.auto("hourly")
        self.assertEqual(code, EXIT_OK)
        self.assertIn("hourly: no schedule", out)

    def test_off_removes_the_plist_of_a_job_that_is_not_loaded(self):
        self.auto(str(self.md), "daily 3am")
        self.launchctl.loaded.clear()
        self.launchctl.calls.clear()
        code, _, _ = self.auto(str(self.md), "--off")
        self.assertEqual((code, self.launchctl.verbs()), (EXIT_OK, ["print"]))
        self.assertFalse(self.plist.exists())

    def test_list_names_every_schedule_and_no_other_plist(self):
        code, out, _ = self.auto("--list")
        self.assertEqual(code, EXIT_OK)
        self.assertIn(f"no md2gdoc schedule in {self.agents}", out)
        other = self.tmp_path / "notes.md"
        other.write_text("# Notes\n\n- one\n", encoding="utf-8")
        self.run_cmd("init", str(other))
        self.auto(str(self.md), "daily 3am")
        self.auto(str(other), "mon,thu 6pm")
        (self.agents / "com.example.agent.plist").write_bytes(plistlib.dumps({"Label": "com.example.agent"}))
        # the prefix alone does not make a plist md2gdoc's: no marker, another Label, or not a plist at all
        (self.agents / "md2gdoc.auto.x.00000000.plist").write_bytes(
            plistlib.dumps({"Label": "md2gdoc.auto.x.00000000"}))
        (self.agents / "md2gdoc.auto.y.00000000.plist").write_bytes(plistlib.dumps(
            {"Label": "elsewhere", "EnvironmentVariables": {AUTO_FILE: "/y.md"}}))
        (self.agents / "md2gdoc.auto.z.00000000.plist").write_text("not a plist", encoding="utf-8")
        self.launchctl.loaded.discard(auto_label(other))
        self.launchctl.calls.clear()
        code, out, _ = self.auto("--list")
        self.assertEqual(code, EXIT_OK)
        self.assertEqual(out.splitlines(), [f"0 18 * * 1,4  {other}  ({auto_label(other)}, not loaded)",
                                            f"0 3 * * *  {self.md}  ({self.label})"])
        self.assertEqual(self.launchctl.verbs(), ["print", "print"])

    def test_a_plist_md2gdoc_did_not_write_is_left_alone(self):
        self.agents.mkdir()
        foreign = plistlib.dumps({"Label": self.label, "ProgramArguments": ["/bin/true"]})
        self.plist.write_bytes(foreign)
        for argv in ((str(self.md), "daily 3am"), (str(self.md), "--off")):
            with self.assertRaises(SystemExit) as e:
                self.auto(*argv)
            self.assertIn("is not a schedule md2gdoc wrote; auto leaves it alone", e.exception.code)
        self.assertEqual((self.plist.read_bytes(), self.launchctl.calls), (foreign, []))

    def test_a_failed_first_install_leaves_nothing_installed(self):
        self.launchctl.fail["bootstrap"] = 5
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "daily 3am")
        self.assertEqual(e.exception.code, f"md2gdoc: `launchctl bootstrap gui/501 {self.plist}` failed (5: "
                                           f"Input/output error); nothing is installed now")
        self.assertIn(("error", "5"), self.launchctl.calls)
        self.assertEqual((list(self.agents.iterdir()), self.launchctl.loaded), ([], set()))  # no plist for a login
        code, obj = self.auto_json(str(self.md), "daily 3am")
        self.assertEqual((code, obj["reason"]), (EXIT_ERROR, "error"))
        self.assertIn("nothing is installed now", obj["message"])

    def test_a_failed_bootout_leaves_the_schedule_that_was_there(self):
        self.auto(str(self.md), "daily 3am")
        before = self.plist.read_bytes()
        self.launchctl.fail["bootout"] = 5
        self.launchctl.calls.clear()
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "hourly")
        self.assertEqual(e.exception.code, f"md2gdoc: `launchctl bootout gui/501/{self.label}` failed (5: "
                                           f"Input/output error); the schedule that was there before is unchanged "
                                           f"and loaded")
        self.assertEqual((self.plist.read_bytes(), self.launchctl.loaded), (before, {self.label}))
        self.assertNotIn("bootstrap", self.launchctl.verbs())  # the new plist was never written, so never loaded
        self.assertEqual([path.name for path in self.agents.iterdir()], [self.plist.name])
        code, out, _ = self.auto(str(self.md))
        self.assertIn("0 3 * * *, next ", out)

    def test_a_failed_bootstrap_of_a_replacement_puts_the_old_schedule_back(self):
        self.auto(str(self.md), "daily 3am")
        before = self.plist.read_bytes()
        self.launchctl.fail["bootstrap"] = [5]  # the new plist is refused, the old one loads again
        self.launchctl.calls.clear()
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "hourly")
        self.assertEqual(e.exception.code, f"md2gdoc: `launchctl bootstrap gui/501 {self.plist}` failed (5: "
                                           f"Input/output error); the schedule that was there before is unchanged "
                                           f"and loaded")
        self.assertEqual((self.plist.read_bytes(), self.launchctl.loaded), (before, {self.label}))
        self.assertEqual(self.launchctl.verbs(), ["print", "bootout", "print", "bootstrap", "error", "print",
                                                  "bootstrap"])
        self.assertEqual([path.name for path in self.agents.iterdir()], [self.plist.name])

    def test_a_replacement_and_an_old_schedule_that_both_fail_to_load_leave_nothing(self):
        self.auto(str(self.md), "daily 3am")
        self.launchctl.fail["bootstrap"] = 5
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "hourly")
        self.assertTrue(e.exception.code.endswith("failed (5: Input/output error); the schedule that was there "
                                                  "before could not be loaded again and is removed; nothing is "
                                                  "installed now"), e.exception.code)
        self.assertEqual((list(self.agents.iterdir()), self.launchctl.loaded), ([], set()))
        code, out, _ = self.auto(str(self.md))
        self.assertIn(f"{self.md}: no schedule", out)

    def no_space(self, after: int = 0):
        """A patch of `Path.write_bytes` that lets `after` writes through, then fails each as a full disk does."""
        written, left = Path.write_bytes, [after]

        def write(path, data):
            if left[0] <= 0:
                raise OSError(28, "No space left on device")
            left[0] -= 1
            return written(path, data)

        return patch.object(Path, "write_bytes", write)

    def test_a_plist_that_cannot_be_written_fails_before_the_old_job_is_unloaded(self):
        with self.no_space(), self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "daily 3am")
        self.assertEqual(e.exception.code, f"md2gdoc: {self.plist} was not written ([Errno 28] No space left on "
                                           f"device); nothing was changed, so nothing is installed")
        self.assertEqual((list(self.agents.iterdir()), self.launchctl.calls), ([], []))
        self.auto(str(self.md), "daily 3am")
        before = self.plist.read_bytes()
        self.launchctl.calls.clear()
        with self.no_space(), self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "hourly")
        self.assertEqual(e.exception.code, f"md2gdoc: {self.plist} was not written ([Errno 28] No space left on "
                                           f"device); nothing was changed, so the schedule that was there before is "
                                           f"as it was")
        self.assertEqual(self.launchctl.calls, [])  # never unloaded
        self.assertEqual((self.plist.read_bytes(), self.launchctl.loaded), (before, {self.label}))
        self.assertEqual([path.name for path in self.agents.iterdir()], [self.plist.name])
        with self.no_space():
            code, obj = self.auto_json(str(self.md), "hourly")
        self.assertEqual((code, obj["reason"]), (EXIT_ERROR, "error"))

    def test_a_folder_that_cannot_be_made_is_a_message(self):
        self.agents.write_text("a file where the folder would be", encoding="utf-8")
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "daily 3am")
        self.assertIn(f"md2gdoc: {self.plist} was not written (", e.exception.code)
        self.assertIn("nothing was changed, so nothing is installed", e.exception.code)
        self.assertEqual(self.launchctl.calls, [])

    def test_an_old_plist_still_in_place_is_loaded_again_without_being_written(self):
        self.auto(str(self.md), "daily 3am")
        before, inode = self.plist.read_bytes(), self.plist.stat().st_ino
        self.launchctl.calls.clear()

        def refuse(src, dst):
            raise OSError(1, "Operation not permitted")

        # the new plist is written, its move into place fails after the unload, and the disk takes no more writes
        with self.no_space(after=1), patch("md2gdoc.os.replace", refuse), self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "hourly")
        self.assertEqual(e.exception.code, f"md2gdoc: {self.plist} was not written ([Errno 1] Operation not "
                                           f"permitted); the schedule that was there before is unchanged and loaded")
        self.assertEqual(self.launchctl.calls, [
            ("print", f"gui/501/{self.label}"), ("bootout", f"gui/501/{self.label}"),
            ("print", f"gui/501/{self.label}"), ("print", f"gui/501/{self.label}"),
            ("bootstrap", "gui/501", str(self.plist))])
        self.assertEqual((self.plist.read_bytes(), self.plist.stat().st_ino, self.launchctl.loaded),
                         (before, inode, {self.label}))
        self.assertEqual([path.name for path in self.agents.iterdir()], [self.plist.name])

    def test_the_new_plist_is_whole_beside_the_old_one_before_the_unload_then_moved_into_place(self):
        self.auto(str(self.md), "daily 3am")
        before = self.plist.read_bytes()
        beside = self.plist.with_name(self.plist.name + ".new")
        seen, moves, replace = [], [], os.replace

        def look(args):
            if args[0] in ("bootout", "bootstrap"):
                new = (plistlib.loads(beside.read_bytes())["EnvironmentVariables"][AUTO_WHEN] if beside.exists()
                       else None)
                mode = beside.stat().st_mode & 0o777 if beside.exists() and os.name != "nt" else None
                seen.append((args[0], new, mode, self.read_plist()["EnvironmentVariables"][AUTO_WHEN]))

        def move(src, dst):
            moves.append((str(src), str(dst), self.plist.read_bytes() == before))
            return replace(src, dst)

        self.launchctl.seen = look
        with patch("md2gdoc.os.replace", move):
            code, _, _ = self.auto(str(self.md), "hourly")
        self.assertEqual(code, EXIT_OK)
        mode = None if os.name == "nt" else 0o644
        self.assertEqual(seen, [("bootout", "0 * * * *", mode, "0 3 * * *"), ("bootstrap", None, None, "0 * * * *")])
        self.assertEqual(moves, [(str(beside), str(self.plist), True)])  # the old plist whole until the one move
        self.assertEqual([path.name for path in self.agents.iterdir()], [self.plist.name])

    def test_a_job_a_failed_bootstrap_left_loaded_is_unloaded(self):
        def load_anyway(args):
            if args[0] == "bootstrap":
                self.launchctl.loaded.add(self.label)

        self.launchctl.seen = load_anyway
        self.launchctl.fail["bootstrap"] = 5
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "daily 3am")
        self.assertTrue(e.exception.code.endswith("; nothing is installed now"), e.exception.code)
        self.assertEqual(self.launchctl.calls[-2:], [("print", f"gui/501/{self.label}"),
                                                     ("bootout", f"gui/501/{self.label}")])
        self.assertEqual((list(self.agents.iterdir()), self.launchctl.loaded), ([], set()))  # no job with no plist

    def test_a_failed_off_keeps_the_plist(self):
        self.auto(str(self.md), "daily 3am")
        self.launchctl.fail["bootout"] = 5
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "--off")
        self.assertIn("`launchctl bootout", e.exception.code)
        self.assertTrue(self.plist.exists())  # still loaded, so its record stays

    def test_the_plist_is_mode_0644_whatever_the_umask(self):
        if os.name == "nt":
            self.skipTest("no file modes")
        for umask in (0o000, 0o077):
            before = os.umask(umask)
            try:
                self.auto(str(self.md), "daily 3am")
            finally:
                os.umask(before)
            self.assertEqual(self.plist.stat().st_mode & 0o777, 0o644, oct(umask))
            self.plist.unlink()

    def test_a_file_typed_without_its_folder_runs_from_that_folder(self):
        self.in_folder(self.tmp_path)
        code, out, _ = self.auto("tasks.md", "daily 3am")
        self.assertEqual(code, EXIT_OK)
        plist = self.read_plist()
        self.assertEqual(plist["ProgramArguments"][-3:], ["auto", "tasks.md", "--run"])  # as typed
        self.assertEqual(plist["WorkingDirectory"], str(self.tmp_path))  # and the folder it was typed in
        self.assertEqual(plist["EnvironmentVariables"][AUTO_FILE], str(self.md))  # the marker is absolute
        self.assertEqual(plist["Label"], self.label)
        # the same schedule by either spelling, and the log's `file` is the absolute path whatever was typed
        code, obj = self.auto_json("tasks.md", "--run")
        self.assertEqual((code, self.logged()[-1]["file"]), (EXIT_OK, str(self.md)))
        for file in ("tasks.md", str(self.md), os.path.join(".", "tasks.md")):
            code, obj = self.auto_json(file)
            self.assertEqual((obj["schedule"], obj["label"], obj["last_run"]["file"]),
                             ("0 3 * * *", self.label, str(self.md)), file)
        code, obj = self.auto_json("tasks.md", "--off")
        self.assertEqual((obj["reason"], self.plist.exists()), ("unscheduled", False))

    def test_one_file_by_two_cases_is_one_schedule(self):
        other = self.md.with_name("TASKS.md")
        if sys.platform != "darwin" or not other.exists():
            self.skipTest("a file system that keeps `TASKS.md` and `tasks.md` apart, or one not asked for its spelling")
        self.assertEqual(auto_path(other), self.md)
        self.assertEqual(auto_path(Path(str(self.tmp_path).upper()) / "Tasks.md"), self.md)
        gone = self.tmp_path / "gone.md"
        self.assertEqual(auto_path(Path(str(self.tmp_path).upper()) / "gone.md"), gone)  # the folder's spelling
        self.auto(str(self.md), "daily 3am")
        self.auto(str(other), "--run")
        self.assertEqual(self.logged()[-1]["file"], str(self.md))
        code, obj = self.auto_json(str(other))
        self.assertEqual((obj["schedule"], obj["label"], obj["last_run"]["reason"]),
                         ("0 3 * * *", self.label, "in_sync"))
        self.auto(str(other), "hourly")  # replaces, never a second one
        self.assertEqual([path.name for path in self.agents.iterdir()], [self.plist.name])
        self.assertEqual(self.read_plist()["EnvironmentVariables"][AUTO_FILE], str(self.md))
        code, obj = self.auto_json(str(other), "--off")
        self.assertEqual((obj["reason"], list(self.agents.iterdir())), ("unscheduled", []))

    def test_show_reads_the_log_of_the_profile_the_schedule_was_installed_with(self):
        self.auto(str(self.md), "daily 3am", "--account", "work")
        self.auto(str(self.md), "--run", "--account", "work")  # as the plist's command does
        work = self.cfg / "work" / AUTO_LOG
        self.assertEqual((work.is_file(), self.log.exists()), (True, False))
        code, obj = self.auto_json(str(self.md))  # no --account: the plist says where its runs are logged
        self.assertEqual((obj["log"], obj["last_run"]["reason"]), (str(work), "in_sync"))
        code, out, _ = self.auto(str(self.md))
        self.assertIn("exit 0, in_sync", out)
        self.assertNotIn("no run of it", out)

    def test_what_is_refused_installs_nothing(self):
        for when, why in (("at dawn", "does not read"), ("* * * * *", "every minute"),
                          ("* 0-22 * * *", "every minute"),
                          ("0 0 1-31 * 1", "a day of the month and a day of the week"),
                          ("0 3 1 * 1", "a day of the month and a day of the week"),
                          ("1-59 1-23 * * 1-5", "6785 entries"), ("0 0 31 2 *", "names no date")):
            with self.assertRaises(SystemExit) as e:
                self.auto(str(self.md), when)
            self.assertIn(why, e.exception.code, when)
        fresh = self.tmp_path / "fresh.md"
        fresh.write_text("# x\n", encoding="utf-8")
        with self.assertRaises(SystemExit) as e:
            self.auto(str(fresh), "daily 3am")
        self.assertIn("no state file", e.exception.code)
        self.assertEqual((self.agents.exists(), self.launchctl.calls), (False, []))

    def test_the_usage_errors(self):
        for argv, why in (([], "needs FILE, or --list"), (["--list", str(self.md)], "takes no FILE"),
                          ([str(self.md), "daily 3am", "--off"], "takes one of"),
                          ([str(self.md), "--run", "--off"], "takes one of"), (["--list", "--off"], "takes one of")):
            with self.assertRaises(SystemExit) as e:
                self.auto(*argv)
            self.assertIn(why, e.exception.code, argv)
        self.assertEqual(self.launchctl.calls, [])

    def test_a_dry_run_prints_the_plist_writes_nothing_and_asks_launchd_nothing(self):
        code, out, err = self.auto(str(self.md), "daily 3am", "--dry-run")
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn(f"would write {self.plist} and load it as {self.label}", out)
        plist = plistlib.loads(out[out.index("<?xml"):].encode("utf-8"))
        self.assertEqual((plist["Label"], plist["StartCalendarInterval"]), (self.label, {"Minute": 0, "Hour": 3}))
        self.assertEqual((self.agents.exists(), self.cfg.exists(), self.launchctl.calls), (False, False, []))
        self.auto(str(self.md), "daily 3am")
        before = self.plist.read_bytes()
        self.launchctl.calls.clear()
        code, out, _ = self.auto(str(self.md), "hourly", "--dry-run")
        self.assertIn(f"would replace {self.plist}", out)
        code, out, _ = self.auto(str(self.md), "--off", "--dry-run")
        self.assertIn(f"would unload {self.label} and remove {self.plist}", out)
        for argv in ((str(self.md),), ("--list",)):
            code, out, _ = self.auto(*argv, "--dry-run")
            self.assertIn("0 3 * * *", out)
        self.assertEqual((self.plist.read_bytes(), self.launchctl.calls), (before, []))

    def test_json_is_one_object_per_command(self):
        code, obj = self.auto_json(str(self.md), "daily 3am", "--dry-run")
        self.assertEqual((code, obj["reason"], obj["installed"], obj["dry_run"], obj["replaced"]),
                         (EXIT_OK, "scheduled", False, True, False))
        self.assertEqual(plistlib.loads(obj["plist_text"].encode("utf-8"))["Label"], self.label)
        code, obj = self.auto_json(str(self.md), "daily 3am")
        self.assertEqual((code, obj["reason"], obj["installed"], obj["schedule"], obj["label"], obj["plist"],
                          obj["log"], obj["file"]),
                         (EXIT_OK, "scheduled", True, "0 3 * * *", self.label, str(self.plist), str(self.log),
                          str(self.md)))
        self.assertNotIn("plist_text", obj)
        self.assertEqual(datetime.datetime.fromisoformat(obj["next_run"]).strftime("%H:%M"), "03:00")
        self.assertIn("scheduled", obj["message"])
        code, obj = self.auto_json(str(self.md))
        self.assertEqual((obj["reason"], obj["schedule"], obj["loaded"], obj["last_run"], obj["log"]),
                         ("schedule", "0 3 * * *", True, None, str(self.log)))
        code, obj = self.auto_json(str(self.md), "--dry-run")
        self.assertIsNone(obj["loaded"])
        code, obj = self.auto_json("--list")
        self.assertEqual((obj["reason"], obj["file"], obj["schedules"]), ("schedules", None, [
            {"label": self.label, "plist": str(self.plist), "file": str(self.md), "schedule": "0 3 * * *",
             "loaded": True}]))
        code, obj = self.auto_json(str(self.md), "--off", "--dry-run")
        self.assertEqual((obj["reason"], obj["removed"]), ("unscheduled", False))
        code, obj = self.auto_json(str(self.md), "--off")
        self.assertEqual((obj["reason"], obj["removed"], obj["schedule"]), ("unscheduled", True, "0 3 * * *"))
        code, obj = self.auto_json(str(self.md), "--off")
        self.assertEqual((code, obj["reason"]), (EXIT_OK, "no_schedule"))
        code, obj = self.auto_json(str(self.md))
        self.assertEqual((code, obj["reason"], obj["schedule"]), (EXIT_OK, "no_schedule", None))
        code, obj = self.auto_json(str(self.md), "at dawn")
        self.assertEqual((code, obj["reason"], obj["file"]), (EXIT_ERROR, "error", str(self.md)))
        self.assertIn("does not read 'at dawn'", obj["message"])


class Unattended(_Auto):
    """`auto FILE --run`, what a schedule runs: a sync in one pass that opens no browser, writes neither side on a
    conflict, and leaves one line in the profile's log."""

    def test_a_clean_run_syncs_both_sides_and_logs_one_line(self):
        self.edit_local("Last synced: 2026-10-21", "Last synced: 2026-12-02")
        self.drive.edit_in_ui("doc-1", "Call the vendor", "Call the vendor today")
        before = datetime.datetime.now().astimezone().replace(microsecond=0)
        code, out, err = self.auto(str(self.md), "--run")
        self.assertEqual((code, err, self.logins), (EXIT_OK, "", [False]))  # asked for a Drive with no login
        self.assertIn("synced https://docs.google.com/document/d/doc-1/edit", out)
        self.assertIn("Call the vendor today", self.md.read_text(encoding="utf-8"))
        self.assertIn("Last synced: 2026-12-02", self.drive.docs["doc-1"])
        (line,) = self.logged()
        self.assertEqual(sorted(line), ["exit", "file", "message", "reason", "time"])
        self.assertEqual((line["exit"], line["reason"], line["file"]), (0, "synced", str(self.md)))
        self.assertEqual(line["message"], out.rstrip("\n"))
        at = datetime.datetime.fromisoformat(line["time"])
        self.assertIsNotNone(at.utcoffset())
        self.assertGreaterEqual(at, before)
        code, out, _ = self.auto(str(self.md), "--run")
        self.assertIn("in sync", out)
        self.assertEqual([entry["reason"] for entry in self.logged()], ["synced", "in_sync"])
        self.assertEqual(self.log.read_text(encoding="utf-8").count("\n"), 2)

    def test_a_conflict_writes_nothing_on_either_side_exits_2_and_is_logged(self):
        self.edit_local("Call the vendor", "Call the vendor, ours")
        self.drive.edit_in_ui("doc-1", "Call the vendor", "Call the vendor, theirs")
        kept = (self.md.read_bytes(), state_path(self.md).read_bytes(), self.drive.docs["doc-1"],
                self.drive.versions["doc-1"])
        code, out, err = self.auto(str(self.md), "--run")
        self.assertEqual((code, out), (EXIT_CONFLICT, ""))
        self.assertIn("conflict: 1 place changed differently on both sides; an unattended run writes neither "
                      f"{self.md} nor the Doc: run `md2gdoc sync {self.md}` by hand", err)
        self.assertEqual((self.md.read_bytes(), state_path(self.md).read_bytes(), self.drive.docs["doc-1"],
                          self.drive.versions["doc-1"]), kept)
        self.assertNotIn(b"<<<<<<<", self.md.read_bytes())
        self.assertEqual(self.drive.calls, ["export", "get_doc", "export"])  # the reads of any sync, and no write
        (line,) = self.logged()
        self.assertEqual((line["exit"], line["reason"], line["file"]), (2, "conflict", str(self.md)))
        self.assertEqual(line["message"], err.rstrip("\n"))
        code, obj = self.auto_json(str(self.md), "--run")
        self.assertEqual((code, obj["reason"], obj["conflicts"], obj["written"], obj["pushed"]),
                         (EXIT_CONFLICT, "conflict", 1, False, False))
        self.assertEqual(self.md.read_bytes(), kept[0])
        # `auto FILE` is where the conflict is seen, and the sync by hand is what writes the markers
        code, out, _ = self.auto(str(self.md))
        self.assertIn(f"last run {self.logged()[-1]['time']}: exit 2, conflict: conflict: 1 place", out)
        code, _, err = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("<<<<<<< api-edited", self.md.read_text(encoding="utf-8"))

    def test_a_conflict_keeps_nothing_to_resolve_until_a_sync_by_hand_marks_it(self):
        # PT-070, PD-004: `pending` is written with the markers, so not by a run that writes none
        self.edit_local("Call the vendor", "Call the vendor, ours")
        self.drive.edit_in_ui("doc-1", "Call the vendor", "Call the vendor, theirs")
        code, _, _ = self.auto(str(self.md), "--run")
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertNotIn("pending", json.loads(state_path(self.md).read_text(encoding="utf-8")))
        code, _, _ = self.run_cmd("sync", str(self.md))
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("pending", json.loads(state_path(self.md).read_text(encoding="utf-8")))
        text = self.md.read_text(encoding="utf-8")
        start, end = text.index("<<<<<<< api-edited\n"), text.index(">>>>>>> hand-edited\n")
        self.md.write_text(text[:start] + "- [ ] T-002 Call the vendor, ours and theirs (due 2026-10-24)\n"
                           + text[end + len(">>>>>>> hand-edited\n"):], encoding="utf-8")
        code, out, err = self.auto(str(self.md), "--run")  # the answer is in the file: the next run sends it
        self.assertEqual((code, err), (EXIT_OK, ""))
        self.assertIn("Call the vendor, ours and theirs", self.drive.docs["doc-1"])
        self.assertNotIn("pending", json.loads(state_path(self.md).read_text(encoding="utf-8")))

    def test_a_conflict_in_a_file_group_writes_none_of_its_files(self):
        notes = self.tmp_path / "notes.md"
        notes.write_text("# Notes\n\n- [ ] N-001 Write the plan\n", encoding="utf-8")
        lead = self.tmp_path / "plan.md"
        lead.write_text("# Plan\n\nA paragraph.\n", encoding="utf-8")
        self.run_cmd("init", str(lead), str(notes))
        code, out, _ = self.auto(str(lead), "daily 3am")
        self.assertEqual(code, EXIT_OK)
        self.assertIn(f"scheduled {lead}'s file group: 0 3 * * *", out)  # the lead file's schedule covers the group
        with self.assertRaises(SystemExit) as e:
            self.auto(str(notes), "daily 3am")
        self.assertIn(f"is in {lead}'s file group; name {lead}", e.exception.code)
        code, out, _ = self.auto(str(notes))
        self.assertIn(f"no schedule; it is in {lead}'s file group, whose schedule is on {lead}", out)
        notes.write_text(notes.read_text(encoding="utf-8").replace("Write the plan", "Write the plan, ours"),
                         encoding="utf-8")
        self.drive.edit_in_ui("doc-2", "Write the plan", "Write the plan, theirs")
        kept = (lead.read_bytes(), notes.read_bytes(), self.drive.docs["doc-2"])
        code, _, err = self.auto(str(lead), "--run")
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn(f"writes neither {lead}'s file group nor the Doc", err)
        self.assertEqual((lead.read_bytes(), notes.read_bytes(), self.drive.docs["doc-2"]), kept)
        self.assertEqual(self.logged()[-1]["file"], str(lead))

    def test_a_state_file_of_older_rules_is_refreshed_and_nothing_else_written_on_a_conflict(self):
        state = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        del state["rules"]  # as a state file from before the rules number
        state_path(self.md).write_text(json.dumps(state), encoding="utf-8")
        self.edit_local("Call the vendor", "Call the vendor, ours")
        self.drive.edit_in_ui("doc-1", "Call the vendor", "Call the vendor, theirs")
        kept = (self.md.read_bytes(), self.drive.docs["doc-1"])
        code, _, _ = self.auto(str(self.md), "--run")
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertEqual((self.md.read_bytes(), self.drive.docs["doc-1"]), kept)
        after = json.loads(state_path(self.md).read_text(encoding="utf-8"))
        self.assertEqual({key: after[key] for key in state}, state)  # the same sync point, now with its rules number
        self.assertIn("rules", after)

    def test_a_dry_run_of_the_unattended_run_logs_nothing(self):
        self.edit_local("Call the vendor", "Call the vendor, ours")
        self.drive.edit_in_ui("doc-1", "Call the vendor", "Call the vendor, theirs")
        code, out, err = self.auto(str(self.md), "--run", "--dry-run")
        self.assertEqual(code, EXIT_CONFLICT)
        self.assertIn("an unattended run writes neither", err)
        self.assertIn("+<<<<<<< api-edited", out)
        self.assertFalse(self.log.exists())

    def test_an_error_is_logged_too(self):
        state_path(self.md).unlink()
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "--run")
        self.assertIn("no state file", e.exception.code)
        (line,) = self.logged()
        self.assertEqual((line["exit"], line["reason"], line["message"]), (1, "error", e.exception.code))

        def broken(account, scope, login=True):
            raise RuntimeError("the network is down")

        self.run_cmd("init", str(self.md))
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(RuntimeError):
            main(["auto", str(self.md), "--run"], drive=broken)
        self.assertEqual(self.logged()[-1]["message"], "md2gdoc: RuntimeError: the network is down")

    class RefreshError(Exception):
        """As google.auth.exceptions.RefreshError: Google's token server refused the token."""

    class TransportError(Exception):
        """As google.auth.exceptions.TransportError: the request never got an answer."""

    def google(self, refresh) -> tuple[dict, list]:
        """Google's libraries faked for the real `connect`, with an expired token whose refresh is `refresh`, and
        the list a browser login would be recorded in. The profile's token and client files are written."""
        opened = []
        creds = types.SimpleNamespace(expired=True, refresh_token="r", valid=False, refresh=refresh,
                                      scopes=[SCOPE_URL + "drive.file"], to_json=lambda: "{}")
        self.creds = creds

        class Flow:
            @staticmethod
            def from_client_secrets_file(client, scopes):
                opened.append(client)
                raise AssertionError("an unattended run started a browser login")

        def module(**names):
            made = types.ModuleType("fake")
            vars(made).update(names)
            return made

        google = {
            "google": module(), "google.auth": module(), "google.auth.transport": module(),
            "google.auth.exceptions": module(RefreshError=self.RefreshError, TransportError=self.TransportError),
            "google.auth.transport.requests": module(Request=object), "google.oauth2": module(),
            "google.oauth2.credentials": module(Credentials=types.SimpleNamespace(
                from_authorized_user_file=lambda token: creds)),
            "google_auth_oauthlib": module(), "google_auth_oauthlib.flow": module(InstalledAppFlow=Flow)}
        profile = self.cfg / "default"
        profile.mkdir(parents=True)
        (profile / "token.json").write_text("{}", encoding="utf-8")
        (profile / "client_secret.json").write_text("{}", encoding="utf-8")
        return google, opened

    def test_a_token_that_does_not_refresh_stops_the_run_with_no_browser(self):
        def refresh(request):
            raise self.RefreshError("invalid_grant: Token has been expired or revoked.")

        google, opened = self.google(refresh)
        profile = self.cfg / "default"
        err = io.StringIO()
        with patch.dict(sys.modules, google), redirect_stderr(err), self.assertRaises(SystemExit) as e:
            main(["auto", str(self.md), "--run"])  # the real `connect`, with Google's libraries faked
        self.assertIn("the token did not refresh (invalid_grant", e.exception.code)
        self.assertIn("an unattended run opens no browser", e.exception.code)
        self.assertNotIn("opening the browser", err.getvalue())
        (profile / "token.json").unlink()
        with patch.dict(sys.modules, google), self.assertRaises(SystemExit) as e:
            main(["auto", str(self.md), "--run"])
        self.assertIn(f"no usable token in {profile / 'token.json'}", e.exception.code)
        self.assertEqual(opened, [])
        self.assertEqual([(line["exit"], line["reason"]) for line in self.logged()], [(1, "error"), (1, "error")])
        self.assertIn("did not refresh", self.logged()[0]["message"])
        code, out, _ = self.auto(str(self.md))
        self.assertIn("exit 1, error: md2gdoc: no usable token", out)
        # by hand, the same token still leads to the login
        with patch.dict(sys.modules, google), redirect_stderr(err), self.assertRaises(AssertionError):
            (profile / "token.json").write_text("{}", encoding="utf-8")
            main(["status", str(self.md)])
        self.assertEqual(len(opened), 1)

    def test_a_network_that_is_down_is_not_a_dead_token(self):
        tries, waits = [], []

        def refresh(request):
            tries.append(request)
            raise self.TransportError("HTTPSConnectionPool(host='oauth2.googleapis.com'): Max retries exceeded")

        google, opened = self.google(refresh)
        with patch.dict(sys.modules, google), patch("md2gdoc.time.sleep", waits.append), \
                self.assertRaises(SystemExit) as e:
            main(["auto", str(self.md), "--run"])
        self.assertIn("md2gdoc: the network did not reach Google to refresh the token (HTTPSConnectionPool",
                      e.exception.code)
        self.assertIn("the token is kept, and the next run tries again", e.exception.code)
        for word in ("did not refresh", "log in", "browser"):  # nothing is wrong with the token
            self.assertNotIn(word, e.exception.code)
        self.assertEqual((len(tries), waits, opened), (2, [REFRESH_WAIT], []))  # one more try, after one short wait
        self.assertLessEqual(REFRESH_WAIT, 10)
        (line,) = self.logged()
        self.assertEqual((line["exit"], line["reason"], line["message"]), (1, "error", e.exception.code))
        code, obj = None, io.StringIO()
        with patch.dict(sys.modules, google), patch("md2gdoc.time.sleep", waits.append), redirect_stdout(obj):
            code = main(["auto", str(self.md), "--run", "--json"])
        self.assertEqual((code, json.loads(obj.getvalue())["reason"]), (EXIT_ERROR, "error"))

    def test_a_network_that_comes_back_at_the_second_try_lets_the_run_through(self):
        tries, waits = [], []

        def refresh(request):
            tries.append(request)
            if len(tries) == 1:
                raise self.TransportError("no route to host")
            self.creds.valid = True

        google, opened = self.google(refresh)
        out = io.StringIO()
        with patch.dict(sys.modules, google), patch("md2gdoc.time.sleep", waits.append), \
                patch("md2gdoc.Drive", lambda creds: self.drive), redirect_stdout(out):
            code = main(["auto", str(self.md), "--run"])
        self.assertEqual((code, len(tries), waits, opened), (EXIT_OK, 2, [REFRESH_WAIT], []))
        self.assertIn("in sync", out.getvalue())
        self.assertEqual([line["reason"] for line in self.logged()], ["in_sync"])

    def test_any_other_refresh_failure_of_an_unattended_run_is_not_called_a_dead_token(self):
        def refresh(request):
            raise RuntimeError("a bug in the refresh")

        google, opened = self.google(refresh)
        with patch.dict(sys.modules, google), patch("md2gdoc.time.sleep") as sleep, \
                redirect_stdout(io.StringIO()), self.assertRaises(RuntimeError):
            main(["auto", str(self.md), "--run"])
        self.assertEqual((sleep.call_count, opened), (0, []))
        self.assertEqual(self.logged()[-1]["message"], "md2gdoc: RuntimeError: a bug in the refresh")

    def test_by_hand_a_network_that_is_down_still_leads_to_the_login_at_once(self):
        tries = []

        def refresh(request):
            tries.append(request)
            raise self.TransportError("no route to host")

        google, opened = self.google(refresh)
        err = io.StringIO()
        with patch.dict(sys.modules, google), patch("md2gdoc.time.sleep") as sleep, redirect_stderr(err), \
                self.assertRaises(AssertionError):
            main(["status", str(self.md)])
        self.assertIn("the token did not refresh (no route to host); opening the browser", err.getvalue())
        self.assertEqual((len(tries), sleep.call_count, len(opened)), (1, 0, 1))


class Log(unittest.TestCase):
    """The last line about a file, found from the end of a log that only grows."""

    def setUp(self):
        self.tmp = tempfile_dir(self)
        self.log = self.tmp / AUTO_LOG
        self.full = self.tmp / "tasks.md"

    def line(self, n: int, file: Path | None = None, pad: int = 0) -> str:
        return json.dumps({"time": f"t{n}", "file": str(file or self.full), "exit": 0, "reason": "in_sync",
                           "message": "m" * pad}) + "\n"

    def test_the_last_line_of_the_file_is_found_past_other_files_and_bad_lines(self):
        self.assertIsNone(last_run(self.log, self.full))  # no log
        self.log.write_text("", encoding="utf-8")
        self.assertIsNone(last_run(self.log, self.full))
        other = self.tmp / "other.md"
        self.log.write_bytes((self.line(1) + self.line(2) + "not json\n" + "[1]\n" + self.line(3, other)).encode()
                             + b"\xff\xfe\n" + b'{"file": 1}')  # no newline at the end
        self.assertEqual(last_run(self.log, self.full)["time"], "t2")
        self.assertEqual(last_run(self.log, other)["time"], "t3")
        self.assertIsNone(last_run(self.log, self.tmp / "none.md"))

    def test_a_line_across_two_reads_is_read_whole(self):
        # the file's one line is first, and long; lines of another file fill several reads after it
        text = self.line(1, pad=AUTO_TAIL + 100) + self.line(2, self.tmp / "other.md", pad=300) * 500
        self.assertGreater(len(text), 3 * AUTO_TAIL)
        self.log.write_text(text, encoding="utf-8")
        self.assertEqual(last_run(self.log, self.full)["time"], "t1")
        for size in (AUTO_TAIL - 1, AUTO_TAIL, AUTO_TAIL + 1, 2 * AUTO_TAIL):  # the cut at every place round a line
            pad = size - len(self.line(3)) - len(self.line(4))
            self.log.write_text(self.line(3) + self.line(4, pad=pad), encoding="utf-8")
            self.assertEqual(last_run(self.log, self.full)["time"], "t4")
            self.log.write_text(self.line(3) + self.line(4, self.tmp / "other.md", pad=pad), encoding="utf-8")
            self.assertEqual(last_run(self.log, self.full)["time"], "t3", size)

    def test_only_the_end_is_read_when_the_last_line_is_there(self):
        self.log.write_text(self.line(1, pad=300) * 1000 + self.line(2), encoding="utf-8")
        read = []
        opened = open

        class Counting:
            """The opened log, its reads counted, and closed when its `with` ends."""

            def __init__(self, f):
                self.f = f

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                self.f.close()

            def seek(self, *args):
                return self.f.seek(*args)

            def read(self, size=-1):
                read.append(size)
                return self.f.read(size)

        def counting(path, *args, **kwargs):
            return Counting(opened(path, *args, **kwargs))

        with patch("builtins.open", counting):
            self.assertEqual(last_run(self.log, self.full)["time"], "t2")
        self.assertEqual(read, [AUTO_TAIL])


class Linux(_Auto):
    """Where md2gdoc installs no schedule: exit 1 and the line to add by hand."""

    platform = "linux"

    def test_install_is_refused_with_the_crontab_line(self):
        code, out, err = self.auto(str(self.md), "daily 3am")
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("auto installs a schedule on macOS only; on Linux, add this line to `crontab -e`:", err)
        line = auto_by_hand("linux", "0 3 * * *", [sys.executable, str(ROOT / "md2gdoc.py"), "auto", str(self.md),
                                                   "--run"], {"MD2GDOC_CONFIG_DIR": str(self.cfg)}, os.getcwd(),
                            "tasks.md")
        self.assertEqual(out, line + "\n")
        self.assertTrue(line.startswith("0 3 * * * cd "))
        self.assertIn(" && env MD2GDOC_CONFIG_DIR=", line)
        self.assertTrue(line.endswith(" --run"))
        self.assertEqual((self.agents.exists(), self.launchctl.calls), (False, []))
        code, obj = self.auto_json(str(self.md), "0 3 1 * 1", "--dry-run")  # cron's own rule alone applies here
        self.assertEqual((code, obj["reason"], obj["installed"], obj["schedule"]),
                         (EXIT_ERROR, "by_hand", False, "0 3 1 * 1"))
        self.assertTrue(obj["line"].startswith("0 3 1 * 1 cd "))
        code, obj = self.auto_json(str(self.md), "* 9-17 * * mon")  # every minute and a name: cron takes both
        self.assertTrue(obj["line"].startswith("* 9-17 * * mon cd "))

    def test_a_file_typed_without_its_folder_stays_as_typed_after_the_cd(self):
        self.in_folder(self.tmp_path)
        code, obj = self.auto_json("tasks.md", "daily 3am")
        # quoted as the shell needs: a path of Windows' own, where the tests run there, holds a backslash
        self.assertTrue(obj["line"].startswith(f"0 3 * * * cd {shlex.quote(str(self.tmp_path))} && "), obj["line"])
        self.assertTrue(obj["line"].endswith(" auto tasks.md --run"), obj["line"])
        self.auto("tasks.md", "--run")
        self.assertEqual(self.logged()[-1]["file"], str(self.md))
        code, obj = self.auto_json("tasks.md")
        self.assertEqual(obj["last_run"]["file"], str(self.md))
        with self.assertRaises(SystemExit) as e:
            self.auto(str(self.md), "at dawn")
        self.assertIn("does not read", e.exception.code)

    def test_the_crontab_line_quotes_its_paths_and_escapes_a_percent(self):
        line = auto_by_hand("linux", "*/15 * * * *", ["/opt/my tools/uv", "run", "--script", "/src/md2gdoc.py", "auto",
                                                      "50% done.md", "--run", "--account", "work"],
                            {"PATH": "/opt/my tools:/usr/bin"}, "/home/me/my docs", "50% done.md")
        self.assertEqual(line, "*/15 * * * * cd '/home/me/my docs' && env PATH='/opt/my tools:/usr/bin' "
                               "'/opt/my tools/uv' run --script /src/md2gdoc.py auto '50\\% done.md' --run "
                               "--account work")

    def test_show_reads_the_log_and_off_and_list_have_nothing_to_act_on(self):
        self.auto(str(self.md), "--run")  # as the line added by hand would
        code, out, _ = self.auto(str(self.md))
        self.assertEqual(code, EXIT_OK)
        self.assertIn("on Linux the schedule is the line added by hand", out)
        self.assertIn("exit 0, in_sync", out)
        for argv, what in (((str(self.md), "--off"), "remove"), (("--list",), "list")):
            with self.assertRaises(SystemExit) as e:
                self.auto(*argv)
            self.assertIn(f"on Linux it has none to {what}", e.exception.code)
        self.assertEqual(self.launchctl.calls, [])


class Windows(_Auto):
    platform = "win32"

    def test_install_is_refused_with_the_schtasks_command(self):
        code, out, err = self.auto(str(self.md), "daily 3am")
        self.assertEqual(code, EXIT_ERROR)
        self.assertIn("auto installs a schedule on macOS only; on Windows, run this once, as you:", err)
        self.assertIn("MD2GDOC_CONFIG_DIR is set in this shell", err)
        self.assertTrue(out.startswith('schtasks /create /tn "md2gdoc auto tasks.md" /sc DAILY /st 03:00 /tr "'), out)
        self.assertTrue(out.rstrip("\n").endswith(' --run"'))
        self.assertIn(str(self.md), out)  # absolute: a task has no folder to start in
        self.assertEqual((self.agents.exists(), self.launchctl.calls), (False, []))

    def test_a_file_typed_without_its_folder_is_absolute_in_the_command(self):
        self.in_folder(self.tmp_path)
        code, obj = self.auto_json("tasks.md", "daily 3am")
        self.assertEqual(code, EXIT_ERROR)
        self.assertTrue(obj["line"].endswith(f' auto {self.md} --run"'), obj["line"])
        code, _, err = self.auto("tasks.md", "0 9,17 * * *")  # no one command: the program to run, absolute too
        self.assertTrue(err.rstrip("\n").endswith(f" auto {self.md} --run"), err)

    def test_the_shapes_schtasks_holds_and_the_one_it_does_not(self):
        command = ["C:\\Program Files\\uv\\uv.exe", "run", "--script", "C:\\src\\md2gdoc.py", "auto",
                   "C:\\Users\\me\\tasks.md", "--run"]
        for cron, when in (("30 15 * * *", "/sc DAILY /st 15:30"), ("0 18 * * 1,4", "/sc WEEKLY /d MON,THU /st 18:00"),
                           ("0 9 * * 1-5", "/sc WEEKLY /d MON,TUE,WED,THU,FRI /st 09:00"),
                           ("0 * * * *", "/sc HOURLY /st 00:00"), ("0 */2 * * *", "/sc HOURLY /mo 2 /st 00:00"),
                           ("*/15 * * * *", "/sc MINUTE /mo 15 /st 00:00")):
            self.assertEqual(auto_by_hand("win32", cron, command, {}, "C:\\Users\\me", "tasks.md"),
                             f'schtasks /create /tn "md2gdoc auto tasks.md" {when} /tr "\\"C:\\Program Files\\uv\\'
                             f'uv.exe\\" run --script C:\\src\\md2gdoc.py auto C:\\Users\\me\\tasks.md --run"', cron)
        for cron in ("0 3 1 * *", "0 3 * 6 *", "0 9,17 * * *", "*/7 * * * *", "0 */5 * * *", "*/15 9-17 * * *",
                     "* * * * *", "0 3 1-31 * 1"):  # the last is every day to cron, not a weekly Monday
            self.assertIsNone(auto_by_hand("win32", cron, command, {}, "C:\\Users\\me", "tasks.md"), cron)
        # a day of the month that begins with `*` is a star to cron: `*/1` with a Monday is Mondays, `*/2` is not
        self.assertIn("/sc WEEKLY /d MON /st 03:00",
                      auto_by_hand("win32", "0 3 */1 * 1", command, {}, "C:\\Users\\me", "tasks.md"))
        self.assertIsNone(auto_by_hand("win32", "0 3 */2 * 1", command, {}, "C:\\Users\\me", "tasks.md"))
        code, out, err = self.auto(str(self.md), "0 9,17 * * *")
        self.assertEqual((code, out), (EXIT_ERROR, ""))
        self.assertIn("`schtasks` has no one line for '0 9,17 * * *'; make a task in Task Scheduler that runs: ", err)
        code, obj = self.auto_json(str(self.md), "0 9,17 * * *")
        self.assertEqual((code, obj["reason"], obj["line"]), (EXIT_ERROR, "by_hand", None))


class Help(unittest.TestCase):
    def test_help_names_auto_its_forms_its_log_and_where_it_installs(self):
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            main(["--help"])
        for word in ("auto FILE WHEN", "auto FILE --off", "auto --list", "auto FILE --run", "`daily 3am`",
                     "`0 3 * * *`", "~/Library/LaunchAgents/md2gdoc.auto.", "On Linux and Windows nothing is installed",
                     "auto.log", "never opens a browser", "writes neither FILE nor the Doc", "by_hand",
                     "the unattended run", "a minute field of `*`", "more than 600 launchd entries", "one name",
                     "Desktop, Documents and Downloads", "asks for a password unless one is given"):
            self.assertIn(word, out.getvalue())
        for word in ("unattended " + "sync", "scheduled " + "run", "600 run times"):  # one name; entries, not times
            self.assertNotIn(word, out.getvalue())
        out = io.StringIO()
        with redirect_stdout(out), self.assertRaises(SystemExit):
            main(["auto", "--help"])
        for word in ("WHEN", "--off", "--list", "--run", "--dry-run", "--json", "--account"):
            self.assertIn(word, out.getvalue())


if __name__ == "__main__":
    unittest.main()
