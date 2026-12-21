"""Avis 👍 / 👎 : boutons Telegram, relève des clics, exploitation des votes."""

from __future__ import annotations

import io
import json
import urllib.error
from pathlib import Path
from unittest.mock import patch

from notifier_telegram import build_telegram_messages_with_offers, notify_offers
from sources.feedback import (
    apply_app_votes,
    collect_votes,
    export_public_votes,
    load_index,
    load_votes,
    preferences_prompt_section,
    register_sent_message,
    resolve_votes,
    save_index,
    vote_key,
    vote_keyboard,
    vote_stats,
)
from watch import run_vote_collection

CHAT = "4242"


class FakeTelegram:
    """Simule l'API Telegram : renvoie des clics et mémorise les appels."""

    def __init__(self, updates=None, fail_with=None):
        self.updates = updates or []
        self.fail_with = fail_with
        self.calls: list[tuple[str, dict]] = []

    def __call__(self, method, payload):
        self.calls.append((method, payload))
        if method == "getUpdates":
            if self.fail_with:
                raise self.fail_with
            return {"ok": True, "result": self.updates}
        return {"ok": True, "result": True}


def click(update_id: int, vote: str, uid: str, message_id: int = 10, chat: str = CHAT) -> dict:
    return {
        "update_id": update_id,
        "callback_query": {
            "id": f"cq{update_id}",
            "data": f"v|{vote}|{vote_key(uid)}",
            "message": {"message_id": message_id, "chat": {"id": int(chat)}},
        },
    }


def test_callback_data_fits_telegram_limit():
    kb = vote_keyboard([(1, vote_key("startups:gh:a-very-long-company-name:1234567890123"))])
    for btn in kb["inline_keyboard"][0]:
        assert len(btn["callback_data"].encode()) <= 64


def test_keyboard_marks_current_vote_and_keeps_app_button():
    key = vote_key("eu:1")
    kb = vote_keyboard([(1, key), (2, vote_key("eu:2"))], {key: {"vote": "up"}}, app_url="https://x.io/")
    texts = [b["text"] for row in kb["inline_keyboard"] for b in row]
    assert "✅👍 1" in texts and "👎 1" in texts and "👍 2" in texts
    assert kb["inline_keyboard"][-1][0]["web_app"]["url"] == "https://x.io/"


def test_numbered_messages_match_button_numbers(make_offer):
    offers = [make_offer(uid=f"startups:{i}", title=f"Motor Control Engineer {i}") for i in range(5)]
    msgs = build_telegram_messages_with_offers(offers, header="🔔 Test", numbered=True)
    numbers = [n for _, numbered in msgs for n, _ in numbered]
    assert numbers == [1, 2, 3, 4, 5]
    for text, numbered in msgs:
        for n, _ in numbered:
            assert f"<b>{n}.</b>" in text


def test_collect_votes_records_toggles_and_ignores_other_chats(make_offer):
    index = {"offers": {}, "messages": {}}
    register_sent_message(index, 10, [(1, make_offer(uid="eu:1")), (2, make_offer(uid="eu:2"))], {"eu:1": 80})
    store = {"last_update_id": 0, "votes": {}}

    tg = FakeTelegram([
        click(1, "up", "eu:1"),
        click(2, "down", "eu:2"),
        click(3, "down", "eu:2"),            # même pouce : vote annulé
        click(4, "up", "eu:1", chat="999"),  # autre conversation : ignoré
    ])
    changed, problems = collect_votes(store, index, CHAT, tg)

    assert problems == []
    assert changed == 3
    assert store["last_update_id"] == 4
    assert store["votes"][vote_key("eu:1")]["vote"] == "up"
    assert vote_key("eu:2") not in store["votes"]
    edits = [p for m, p in tg.calls if m == "editMessageReplyMarkup"]
    assert len(edits) == 1 and edits[0]["message_id"] == 10
    texts = [b["text"] for row in edits[0]["reply_markup"]["inline_keyboard"] for b in row]
    assert "✅👍 1" in texts


def test_next_poll_starts_after_last_update():
    store = {"last_update_id": 41, "votes": {}}
    tg = FakeTelegram([])
    collect_votes(store, {"offers": {}, "messages": {}}, CHAT, tg)
    assert tg.calls[0][1]["offset"] == 42


def test_webhook_conflict_is_reported():
    err = urllib.error.HTTPError("https://api.telegram.org/x", 409, "Conflict", {}, io.BytesIO(b"{}"))
    changed, problems = collect_votes({"last_update_id": 0, "votes": {}}, {}, CHAT, FakeTelegram(fail_with=err))
    assert changed == 0
    assert "webhook" in problems[0]


def test_votes_feed_prompt_stats_and_public_file(tmp_path: Path, make_offer):
    index = {"offers": {}, "messages": {}}
    register_sent_message(
        index, 10,
        [(1, make_offer(uid="eu:1", title="Ingénieur Commande Moteur")), (2, make_offer(uid="eu:2", title="Technicien SAV"))],
        {"eu:1": 85, "eu:2": 60},
    )
    store = {"votes": {vote_key("eu:1"): {"vote": "up", "at": "2"}, vote_key("eu:2"): {"vote": "down", "at": "1"}}}
    resolved = resolve_votes(store, index)

    section = preferences_prompt_section(resolved)
    assert "aimées 👍" in section and "Ingénieur Commande Moteur" in section
    assert "rejetées 👎" in section and "Technicien SAV" in section
    assert vote_stats(resolved) == {"up": 1, "down": 1, "avg_chance_up": 85.0, "avg_chance_down": 60.0}

    out = tmp_path / "votes.json"
    export_public_votes(out, resolved)
    assert json.loads(out.read_text(encoding="utf-8")) == {"votes": {"eu:1": "up", "eu:2": "down"}}
    assert preferences_prompt_section({}) == ""


def test_index_and_votes_files_roundtrip(tmp_path: Path, make_offer):
    path = tmp_path / "vote_index.json"
    index = load_index(path)
    register_sent_message(index, 7, [(1, make_offer(uid="eu:9"))])
    save_index(path, index)
    again = load_index(path)
    assert again["offers"][vote_key("eu:9")]["uid"] == "eu:9"
    assert load_votes(tmp_path / "absent.json") == {"last_update_id": 0, "votes": {}}


def test_notify_offers_sends_vote_buttons_and_registers_index(make_offer, monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "123:abc")
    monkeypatch.setenv("TELEGRAM_CHAT_ID", CHAT)
    offers = [make_offer(uid="eu:1"), make_offer(uid="eu:2", title="Power Electronics Engineer")]
    index = {"offers": {}, "messages": {}}
    with patch("notifier_telegram.send_telegram_message", return_value={"message_id": 55}) as send:
        sent = notify_offers(offers, header="🔔 Test", app_url="https://app/", vote_index=index)
    assert sent == 1
    markup = send.call_args.kwargs["reply_markup"]
    texts = [b["text"] for row in markup["inline_keyboard"] for b in row]
    assert {"👍 1", "👎 1", "👍 2", "👎 2"} <= set(texts)
    assert index["messages"]["55"]["keys"][0][0] == 1
    assert {v["uid"] for v in index["offers"].values()} == {"eu:1", "eu:2"}


def test_apply_app_votes_works_without_telegram_index_and_supports_clear():
    store = {"last_update_id": 0, "votes": {}}
    jobs_by_uid = {
        "startups:gh:1": {
            "uid": "startups:gh:1",
            "title": "Motor Control Engineer",
            "company": "Acme Drives",
            "location": "Munich (DE)",
            "chance_pct": 88,
        },
        "startups:gh:2": {
            "uid": "startups:gh:2",
            "title": "Sales Engineer",
            "company": "OtherCo",
            "location": "Paris (FR)",
            "chance_pct": 40,
        },
    }

    changed = apply_app_votes(
        store,
        {"startups:gh:1": "up", "startups:gh:2": "down", "bad:val": "maybe"},
        jobs_by_uid=jobs_by_uid,
    )
    assert changed == 2
    resolved = resolve_votes(store, {"offers": {}, "messages": {}})
    assert set(resolved) == {"startups:gh:1", "startups:gh:2"}
    assert resolved["startups:gh:1"]["title"] == "Motor Control Engineer"
    assert resolved["startups:gh:1"]["chance_pct"] == 88
    assert vote_stats(resolved) == {"up": 1, "down": 1, "avg_chance_up": 88.0, "avg_chance_down": 40.0}

    prompt = preferences_prompt_section(resolved)
    assert "Motor Control Engineer" in prompt and "Sales Engineer" in prompt

    # Annulation d'un vote depuis la Mini App
    cleared = apply_app_votes(store, {"startups:gh:2": ""})
    assert cleared == 1
    resolved_after = resolve_votes(store, {"offers": {}, "messages": {}})
    assert set(resolved_after) == {"startups:gh:1"}


def test_run_vote_collection_applies_app_votes_even_without_telegram_creds(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.delenv("TELEGRAM_CHAT_ID", raising=False)
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "jobs.json").write_text(
        json.dumps({
            "jobs": [{
                "uid": "vie:999",
                "title": "VIE Power Electronics Engineer",
                "company": "VoltCo",
                "location": "Madrid, Espagne",
                "chance_pct": 91,
            }]
        }),
        encoding="utf-8",
    )
    monkeypatch.setenv("APP_VOTES_JSON", json.dumps({"vie:999": "up"}))

    rc = run_vote_collection(tmp_path)
    assert rc == 0

    saved_state = load_votes(tmp_path / "state" / "votes.json")
    assert saved_state["votes"][vote_key("vie:999")]["vote"] == "up"
    assert saved_state["votes"][vote_key("vie:999")]["title"] == "VIE Power Electronics Engineer"

    public_votes = json.loads((tmp_path / "docs" / "votes.json").read_text(encoding="utf-8"))
    assert public_votes == {"votes": {"vie:999": "up"}}

