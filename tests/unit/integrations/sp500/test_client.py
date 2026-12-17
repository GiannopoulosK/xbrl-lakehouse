import httpx
import pytest

from xbrl_lakehouse.integrations.sp500.client import Sp500Client
from xbrl_lakehouse.integrations.sp500.errors import Sp500Error
from xbrl_lakehouse.integrations.sp500.schemas import IndexMember
from xbrl_lakehouse.integrations.sp500.settings import Sp500Settings

HEADER = "Symbol,Security,Headquarters Location,CIK\n"


def client_for(*, text: str, status: int = 200) -> Sp500Client:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(status_code=status, text=text)
    )
    return Sp500Client(settings=Sp500Settings(), transport=transport)


def test_one_member_per_company() -> None:
    others = "".join(f'T{i},Company {i},"City, State",{i}\n' for i in range(1, 500))
    text = (
        HEADER
        + 'GOOGL,Alphabet Inc. (Class A),"Mountain View, California",1652044\n'
        + 'GOOG,Alphabet Inc. (Class C),"Mountain View, California",1652044\n'
        + others
    )

    members = client_for(text=text).members()

    assert len(members) == 500
    assert (members[0].ticker, members[0].name) == ("GOOGL", "Alphabet Inc.")


@pytest.mark.parametrize(
    ("listed", "name"),
    [
        ("3M", "3M"),
        ("Home Depot (The)", "The Home Depot"),
        ("Lilly (Eli)", "Eli Lilly"),
        ("Fox Corporation (Class B)", "Fox Corporation"),
    ],
)
def test_names_read_naturally(listed: str, name: str) -> None:
    row = {"Symbol": "X", "Security": listed, "CIK": "1"}

    assert IndexMember.model_validate(row).name == name


@pytest.mark.parametrize(
    ("text", "status"),
    [("gone", 404), (HEADER + "A,A,X,1\n", 200), ("Ticker,Name\nA,A\n", 200)],
)
def test_a_list_that_is_missing_cut_off_or_changed_is_refused(
    text: str, status: int
) -> None:
    with pytest.raises(Sp500Error):
        client_for(text=text, status=status).members()
