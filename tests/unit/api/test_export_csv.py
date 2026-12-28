import csv
import io
import zipfile
from datetime import UTC, date, datetime

import pytest
from howsure.flows.account import csv_zip
from howsure.store.account import Rows


def exported(columns: list[str], rows: list[dict]) -> str:
    content = csv_zip({"tasks": Rows(columns, rows)})
    with zipfile.ZipFile(io.BytesIO(content)) as files:
        assert files.namelist() == ["tasks.csv"]
        return files.read("tasks.csv").decode("utf-8-sig")


def exported_value(value: object) -> str:
    [row] = csv.DictReader(io.StringIO(exported(["value"], [{"value": value}]), newline=""))
    return row["value"]


@pytest.mark.parametrize(
    "text", ["=1+1", "+cmd|' /C calc'!A0", "-1+1", "@SUM(A1)", "\t=1", "\r=1", "\n=1", "＝1"]
)
def test_text_that_a_spreadsheet_would_run_is_defused(text):
    assert exported_value(text) == "'" + text


@pytest.mark.parametrize("text", ['Call Zoë, then "rest"', "two\nlines", "a=b", "-5", "+3.5", "", "'quoted"])
def test_plain_text_is_unchanged(text):
    assert exported_value(text) == text


def test_other_values_are_written_plainly():
    assert exported_value(-5) == "-5"
    assert exported_value(None) == ""
    assert exported_value(date(2027, 1, 2)) == "2027-01-02"
    assert exported_value(datetime(2027, 1, 2, 3, 4, tzinfo=UTC)) == "2027-01-02 03:04:00+00:00"


def test_an_empty_table_still_shows_its_columns():
    assert exported(["id", "title"], []).strip() == "id,title"
