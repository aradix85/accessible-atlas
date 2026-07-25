"""History, bookmarks, looking ahead and area queries."""

from __future__ import annotations

from accessibleatlas.core import navigate as nav


class TestHistory:

    def test_back(self):
        history = nav.History()
        history.visit(52.0, 5.0, "a")
        history.visit(53.0, 6.0, "b")
        position = history.back()
        assert position is not None and position.label == "a"

    def test_forward(self):
        history = nav.History()
        history.visit(52.0, 5.0, "a")
        history.visit(53.0, 6.0, "b")
        history.back()
        position = history.forward()
        assert position is not None and position.label == "b"

    def test_edges(self):
        history = nav.History()
        history.visit(52.0, 5.0)
        assert history.back() is None
        assert history.forward() is None

    def test_new_move_clears_forward(self):
        """The way a browser behaves."""
        history = nav.History()
        history.visit(52.0, 5.0, "a")
        history.visit(53.0, 6.0, "b")
        history.back()
        history.visit(54.0, 7.0, "c")
        assert history.forward() is None

    def test_maximum_length(self):
        history = nav.History(maximum=10)
        for i in range(50):
            history.visit(52.0 + i * 0.01, 5.0)
        assert len(history) == 10

    def test_recent_newest_first(self):
        history = nav.History()
        for i, label in enumerate("abc"):
            history.visit(52.0 + i, 5.0, label)
        recent = history.recent(3)
        assert [p.label for p in recent] == ["c", "b", "a"]


class TestBookmarks:

    def test_set_and_get(self, tmp_path):
        bookmarks = nav.Bookmarks(tmp_path / "bm.json")
        bookmarks.set("home", 52.07, 4.30)
        position = bookmarks.get("home")
        assert position is not None and abs(position.lat - 52.07) < 1e-6

    def test_partial_name(self, tmp_path):
        bookmarks = nav.Bookmarks(tmp_path / "bm.json")
        bookmarks.set("veluwe north", 52.1, 5.8)
        assert bookmarks.get("velu") is not None

    def test_persists(self, tmp_path):
        path = tmp_path / "bm.json"
        nav.Bookmarks(path).set("x", 1.0, 2.0)
        assert nav.Bookmarks(path).get("x") is not None

    def test_remove(self, tmp_path):
        bookmarks = nav.Bookmarks(tmp_path / "bm.json")
        bookmarks.set("gone", 1.0, 2.0)
        assert bookmarks.remove("gone")
        assert bookmarks.get("gone") is None

    def test_corrupt_file_is_survivable(self, tmp_path):
        path = tmp_path / "bm.json"
        path.write_text("this is not json")
        bookmarks = nav.Bookmarks(path)
        assert len(bookmarks) == 0


class TestLook:

    def test_finds_border(self):
        """Going east from the Netherlands you reach Germany."""
        observations = nav.look(52.10, 5.80, 90, 300_000, steps=30)
        text = " ".join(o.detail for o in observations)
        assert "Germany" in text

    def test_finds_coast(self):
        observations = nav.look(52.10, 5.80, 315, 300_000, steps=30)
        assert any(o.kind == "coast" for o in observations)

    def test_distances_increase(self):
        observations = nav.look(52.10, 5.80, 90, 300_000, steps=30)
        distances = [o.distance_m for o in observations]
        assert distances == sorted(distances)


class TestArea:

    def test_distance_between(self):
        result = nav.distance_between(52.37, 4.90, 48.86, 2.35)
        assert 420_000 < result["distance_m"] < 440_000
        assert result["compass_there"].startswith("S")

    def test_distance_to_place(self):
        result = nav.distance_to_place(52.07, 4.30, "Kharkiv")
        if result:
            assert 2000 < result["distance_m"] / 1000 < 2500

    def test_places_within_radius(self):
        found = nav.places_within(52.10, 5.80, 30, min_pop=20000)
        assert found
        assert all(p.distance_m <= 30_000 for p in found)

    def test_largest_first(self):
        found = nav.places_within(52.10, 5.80, 40, min_pop=20000)
        populations = [p.population or 0 for p in found]
        assert populations == sorted(populations, reverse=True)


class TestDirections:

    def test_eight_directions(self):
        assert len(nav.DIRECTIONS) == 8

    def test_naming(self):
        assert nav.direction_name(45.0) == "northeast"
        assert nav.direction_name(0.0) == "north"
