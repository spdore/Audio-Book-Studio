"""Seven bounded, operator-triggered specialists must not mutate source or call other roles."""
import unittest
from unittest.mock import patch

from studio import story

LOCAL = {"model": "fixture", "base_url": "http://127.0.0.1:11434/v1"}


class SpecialistTests(unittest.TestCase):
    def test_each_specialist_is_one_explicit_call_with_unique_brief(self):
        self.assertEqual(len(story._SPECIALISTS), 7)
        sys_prompts = set()
        for name in story._SPECIALISTS:
            with self.subTest(name=name), patch.object(story, "_complete", return_value="建议草稿") as provider:
                q = dict(stage="specialist", specialist=name, draft="唯一的素材", model="local-test")
                result = story.write_story(q, LOCAL)
                provider.assert_called_once()
                messages = provider.call_args.args[3]
                sys_prompts.add(messages[0]["content"])
                self.assertIn(q["draft"], messages[1]["content"])
                self.assertEqual(result, {"stage":"specialist","specialist":name,"text":"建议草稿","model":"local-test"})
                self.assertEqual(q["draft"], "唯一的素材")
        self.assertEqual(len(sys_prompts), 7)

    def test_reject_unknown_role_empty_and_oversize_before_contacting_model(self):
        for q in ({"specialist":"arbitrary","draft":"x"},{"specialist":"world","constraints":"only"},
                  {"specialist":"facts","draft":["invalid"]},{"specialist":"character","draft":"x"*100001}):
            with self.subTest(keys=q.keys()), patch.object(story, "_complete") as provider:
                with self.assertRaises(ValueError):
                    story.write_story({"stage":"specialist",**q}, LOCAL)
                provider.assert_not_called()
