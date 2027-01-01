import json
import uuid

from ..common import *

LONGEST_NAME = 24


class CaptainMixin:
    """Who the player is: a name for other people to use, and a voyage that keeps its own autosave."""

    DEFAULT_PLAYER_NAME = "Captain"

    def initialise_captain(self):
        self.player_name = self.DEFAULT_PLAYER_NAME
        self.original_ship_name = self.player_ship_name
        self.voyage_id = uuid.uuid4().hex
        self._autosave_slot = None

    def captain_for_save(self):
        return {"player_name": self.player_name, "original_ship_name": self.original_ship_name, "voyage_id": self.voyage_id}

    def restore_captain(self, saved):
        self.initialise_captain()
        self.player_name = self.clean_player_name(saved.get("player_name", ""))
        self.original_ship_name = str(saved.get("original_ship_name") or STARTING_SHIP_NAME)
        self.voyage_id = str(saved.get("voyage_id") or self.voyage_id)

    def clean_player_name(self, name):
        words = "".join(character for character in str(name) if character.isprintable() and character not in "<>").split()
        return " ".join(words)[:LONGEST_NAME].strip() or self.DEFAULT_PLAYER_NAME

    def take_answer(self, key, answer, mission=None):
        """Keep what the player typed in a conversation, and give back what it was taken to be."""
        answer = answer.strip()
        if key == "player_name":
            self.player_name = self.clean_player_name(answer or self.player_name)
            return self.player_name
        if answer:
            self.set_script_variable(key, answer)
        return str(self.script_variable(key) or "...")

    def autosave_slot_name(self):
        """Autosave_ and the player's name, with a number if another voyage has that already."""
        if self._autosave_slot is None or self._autosave_slot[0] != self.player_name:
            stem = self.clean_save_name(f"{AUTOSAVE_SLOT_NAME}_{self.player_name}")
            number = 1
            while not self.may_autosave_over(slot := stem if number == 1 else f"{stem} {number}"):
                number += 1
            self._autosave_slot = (self.player_name, slot)
        return self._autosave_slot[1]

    def may_autosave_over(self, slot):
        path = self.save_directory() / f"{slot}{SAVE_FILE_EXTENSION}"
        if not path.is_file():
            return True
        try:
            return json.loads(path.read_text(encoding="utf-8"))["captain"]["voyage_id"] == self.voyage_id
        except (OSError, ValueError, KeyError, TypeError):
            return False
