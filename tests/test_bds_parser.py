import unittest

from bs4 import BeautifulSoup

from parsers.bds import parse_all


class BdsParserTests(unittest.TestCase):
    def test_accepts_changed_container_when_activity_links_remain(self):
        soup = BeautifulSoup(
            """
            <div class="recent-activity-redesign">
              <small>
                <a href="index.php?action=ss&serieid=123">Serie</a>
                <a href="episodio">S01E02</a>
                <img title="Assistiu" />
                <time datetime="2026-12-06T10:00:00-03:00"></time>
              </small>
            </div>
            """,
            "html.parser",
        )

        activities = parse_all(soup)

        self.assertEqual(len(activities), 1)
        self.assertEqual(activities[0]["serie"], "Serie")
        self.assertEqual(activities[0]["episodio"], "S01E02")

    def test_empty_page_is_not_a_parser_exception(self):
        soup = BeautifulSoup("<html></html>", "html.parser")
        self.assertEqual(parse_all(soup), [])


if __name__ == "__main__":
    unittest.main()
