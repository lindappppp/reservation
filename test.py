import os
import requests
import pytest
from sqlalchemy import create_engine, text


# Allow overriding base URL via env; default to local backend port 8001
BASE_URL = os.getenv("BASE_URL", "http://localhost:8001")
facility_id_name_map = {}
facility_name_id_map = {}
room_id_name_map = {}
room_name_id_map = {}

@pytest.fixture(autouse=True)
def clean_db():
    global facility_id_name_map, facility_name_id_map, room_id_name_map, room_name_id_map
    """Hard clear all related tables before each test (no soft deletes).
    Uses TRUNCATE with CASCADE; DDL auto-commits so no explicit commit needed."""
    db_url = os.getenv("DATABASE_URL", "postgresql://postgres:postgres@localhost:5432/reservation_db")
    engine = create_engine(db_url)
    # Use engine.begin() to ensure transactional context; TRUNCATE is DDL and will commit automatically.
    with engine.begin() as conn:
        conn.execute(text('TRUNCATE TABLE roomfacility, booking, room, facilities, "user" RESTART IDENTITY CASCADE'))
    create_facility("录音室")
    create_facility("原始鼓")
    create_facility("吉他")
    create_facility("电鼓")
    facilities = list_facilities()
    facs = facilities.json()
    facility_id_name_map = {f["id"]: f["name"] for f in facs}
    facility_name_id_map = {f["name"]: f["id"] for f in facs}
    create_room("教室3", facility_ids=[facility_name_id_map["原始鼓"]])
    create_room("教室4", facility_ids=[facility_name_id_map["原始鼓"], facility_name_id_map["录音室"]])
    create_room("教室1", facility_ids=[facility_name_id_map["电鼓"]])
    create_room("教室2", facility_ids=[facility_name_id_map["电鼓"], facility_name_id_map["吉他"]])
    rooms = list_rooms()
    rms = rooms.json()
    room_id_name_map = {r["id"]: r["name"] for r in rms}
    room_name_id_map = {r["name"]: r["id"] for r in rms}
    yield

def create_facility(name: str):
    return requests.post(f"{BASE_URL}/facilities/", json={"name": name})


def create_room(name: str, facility_ids=None, status: str = "available"):
    payload = {"name": name, "status": status, "facility_ids": facility_ids or []}
    return requests.post(f"{BASE_URL}/rooms/", json=payload)


def list_rooms(include_deleted: bool = False):
    suffix = "?include_deleted=true" if include_deleted else ""
    return requests.get(f"{BASE_URL}/rooms/{suffix}")


def get_room(rid: int):
    return requests.get(f"{BASE_URL}/rooms/{rid}")


def update_room(rid: int, name=None, status=None, facility_ids=None):
    payload = {}
    if name is not None:
        payload["name"] = name
    if status is not None:
        payload["status"] = status
    if facility_ids is not None:
        payload["facility_ids"] = facility_ids
    return requests.put(f"{BASE_URL}/rooms/{rid}", json=payload)


def delete_room(rid: int):
    return requests.delete(f"{BASE_URL}/rooms/{rid}")


def create_facility(name: str):
    r = requests.post(f"{BASE_URL}/facilities/", json={"name": name})
    return r


def list_facilities(include_deleted: bool = False):
    suffix = "?include_deleted=true" if include_deleted else ""
    return requests.get(f"{BASE_URL}/facilities/{suffix}")


def get_facility(fid: int):
    return requests.get(f"{BASE_URL}/facilities/{fid}")


def update_facility(fid: int, name: str | None):
    payload = {} if name is None else {"name": name}
    return requests.put(f"{BASE_URL}/facilities/{fid}", json=payload)


def delete_facility(fid: int):
    return requests.delete(f"{BASE_URL}/facilities/{fid}")


def test_soft_delete_facility_detaches_from_rooms():
    # Soft delete facility
    fid = facility_name_id_map["原始鼓"]
    del_resp = requests.delete(f"{BASE_URL}/facilities/{fid}")
    assert del_resp.status_code == 200
    # Room should no longer list the facility
    rooms = list_rooms().json()
    for r in rooms:
        assert all(f["id"] != fid for f in r["facilities"])


def test_soft_delete_room_detaches_facilities():
    rid = room_name_id_map["教室4"]
    # Soft delete room
    assert delete_room(rid).status_code == 200
    # Facility still active; create another room linking same facility
    fid = facility_name_id_map["原始鼓"]
    room_linked = get_facility(fid).json()["rooms"]
    assert len(room_linked) == 1
    assert room_linked[0]["id"] == room_name_id_map["教室3"]
    fid = facility_name_id_map["录音室"]
    room_linked = get_facility(fid).json()["rooms"]
    assert not room_linked or len(room_linked) == 0 

def test_new_after_soft_delete_facility_detaches_from_rooms():
    # Soft delete facility
    fid = facility_name_id_map["原始鼓"]
    del_resp = requests.delete(f"{BASE_URL}/facilities/{fid}")
    assert del_resp.status_code == 200
    # Room should no longer list the facility
    rooms = list_rooms().json()
    for r in rooms:
        assert all(f["id"] != fid for f in r["facilities"])
    # Recreate facility with same name
    r2 = create_facility("原始鼓")
    assert r2.status_code == 200
    new_fid = r2.json()["id"]
    assert new_fid != fid
    # Ensure no rooms linked to new facility
    room_linked = get_facility(new_fid).json()["rooms"]
    assert not room_linked or len(room_linked) == 0
    # Room should no longer list the facility
    rooms = list_rooms().json()
    for r in rooms:
        assert all(f["id"] != new_fid for f in r["facilities"])
    update_room(rid=room_name_id_map["教室3"], facility_ids=[new_fid])
    updated_room = get_room(room_name_id_map["教室3"]).json()
    facility_ids = [f["id"] for f in updated_room["facilities"]]
    assert new_fid in facility_ids
