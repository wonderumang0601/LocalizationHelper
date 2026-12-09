"""Offline checks (no network): python -m unittest test_translate"""
import unittest

from translate import ELEMENT, translate_element, translate_many, translate_xml

fake = lambda text, to: "[" + text + "]"  # stands in for Google so we can see exactly what was sent


class TranslateTest(unittest.TestCase):
    def test_placeholders_kept(self):
        self.assertEqual(translate_xml("Hello %1$s, you have %d new", "fr", fake), "[Hello %1$s, you have %d new]")

    def test_placeholders_can_move(self):
        sent = []
        move = lambda t, to: sent.append(t) or "{3} avant {1}"
        self.assertEqual(translate_xml("a %s b %d", "fr", move), "%d avant %s")
        self.assertEqual(sent, ["a {1} b {3}"])

    def test_lost_marker_falls_back_to_pieces(self):
        lossy = lambda t, to: "oops" if "{" in t else "[" + t + "]"
        self.assertEqual(translate_xml("Hi %s there", "fr", lossy), "[Hi ]%s[ there]")

    def test_escapes_and_tags(self):
        self.assertEqual(translate_xml("Don\\'t\\nstop <b>now</b> &amp; go", "fr", fake),
                         "[Don\\'t\\nstop <b>now</b> &amp; go]")

    def test_quotes_around_placeholder_escaped(self):
        self.assertEqual(translate_xml('the keyword "%s"?', "fr", lambda t, to: t), 'the keyword \\"%s\\"?')

    def test_output_is_escaped(self):
        self.assertEqual(translate_xml("x", "fr", lambda t, to: "l'a & <b>"), "l\\'a &amp; &lt;b&gt;")

    def test_no_letters_untouched(self):
        self.assertEqual(translate_xml(" %1$d / %2$d ", "fr", fake), " %1$d / %2$d ")

    def test_reference_and_tools_attr(self):
        self.assertEqual(translate_element("string", ' name="a" tools:ignore="X"', "@string/b", "fr", fake),
                         '<string name="a">@string/b</string>')

    def test_array_items(self):
        self.assertEqual(translate_element("string-array", ' name="d"', "\n  <item>Mon</item>\n", "fr", fake),
                         '<string-array name="d">\n  <item>[Mon]</item>\n</string-array>')

    def test_array_not_read_as_string(self):
        xml = '<string-array name="d"><item>a</item></string-array><string name="h">x</string>'
        self.assertEqual([m.group(1) for m in ELEMENT.finditer(xml)], ["string-array", "string"])

    def test_batching_and_fallback(self):
        calls = []
        upper = lambda t, to: calls.append(t) or t.upper()
        self.assertEqual(translate_many(["a", "b"], "fr", upper), {"a": "A", "b": "B"})
        self.assertEqual(calls, ["a\nb"])  # one request for both
        merge = lambda t, to: t.replace("\n", " ").upper()  # Google merged the lines
        self.assertEqual(translate_many(["a", "b"], "fr", merge), {"a": "A", "b": "B"})


if __name__ == "__main__":
    unittest.main()
