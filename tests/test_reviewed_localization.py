import json
import tempfile
import unittest
from pathlib import Path

from scripts.lah_quickref import (
    DEFAULT_MASTER_UPDATES_PATH, DEFAULT_SNAPSHOT_DIR, build_catalog, render_static_html,
)
from tests import test_lah_quickref as fixtures


class ReviewedLocalizationTest(unittest.TestCase):
    def test_empty_base_with_official_conditions_does_not_use_draft(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            key = "SKILL_DESCRIPTION_1001105"
            self.build(directory, {key: {
                "value": "不能替代官中", "scope": "displayed", "reviewStatus": "approved",
            }})
            skills_path = directory / "SkillMaster-20260815"
            skills = json.loads(skills_path.read_text(encoding="utf-8"))
            skills["1001105"]["description"] = ""
            skills_path.write_text(json.dumps(skills), encoding="utf-8")
            path = directory / "ChineseSimplified-20260815.json"
            localized = json.loads(path.read_text(encoding="utf-8"))
            del localized[key]
            path.write_text(json.dumps(localized), encoding="utf-8")
            catalog = build_catalog(directory, master_updates_path=directory / "updates.json")
            skill = next(row["after"] for row in catalog["skillUpgrades"]
                         if row["after"]["skillId"] == "1001105")
            self.assertEqual(skill["descriptionSource"], "官方简中")
            self.assertEqual(skill["officialChineseAvailability"], "完整官方简中")
            self.assertNotIn("不能替代", skill["description"])

    def test_displayed_translation_completes_partial_upgrade_without_replacing_official(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            key = "SKILL_DESCRIPTION_1001105"
            draft = {
                "value": "官方强化基础说明\n官方唯一强化二\n已审最高强化一\n官方并列后者",
                "originalJapanese": "日文强化描述\n唯一强化二\n最高强化一\n并列后者",
                "scope": "displayed", "reviewStatus": "approved",
            }
            catalog = self.build(directory, {key: draft})
            official = next(row["after"] for row in catalog["skillUpgrades"]
                            if row["after"]["skillId"] == "1001105")
            self.assertEqual(official["descriptionSource"], "官方简中")
            self.assertNotIn("已审", official["description"])

            path = directory / "ChineseSimplified-20260815.json"
            localized = json.loads(path.read_text(encoding="utf-8"))
            del localized["SKILL_EFFECT_CONDITION_DESCRIPTION_1001105_3"]
            path.write_text(json.dumps(localized, ensure_ascii=False), encoding="utf-8")
            catalog = build_catalog(directory, master_updates_path=directory / "updates.json")
            partial = next(row["after"] for row in catalog["skillUpgrades"]
                           if row["after"]["skillId"] == "1001105")
            self.assertEqual(partial["description"], draft["value"])
            self.assertEqual(partial["descriptionSource"], "审核暂译")
            self.assertEqual(partial["originalDescription"], draft["originalJapanese"])
            self.assertIn("部分官方简中", partial["officialChineseAvailability"])

            updates = json.loads((directory / "updates.json").read_text(encoding="utf-8"))
            updates["reviewedTranslations"][key]["reviewStatus"] = "pending"
            (directory / "updates.json").write_text(json.dumps(updates), encoding="utf-8")
            catalog = build_catalog(directory, master_updates_path=directory / "updates.json")
            pending = next(row["after"] for row in catalog["skillUpgrades"]
                           if row["after"]["skillId"] == "1001105")
            self.assertEqual(pending["descriptionSource"], "部分日文回退")
            self.assertNotIn("已审", pending["description"])

    def test_barrel_upgrade_translation_keeps_all_highest_effects(self):
        catalog = build_catalog(DEFAULT_SNAPSHOT_DIR, master_updates_path=DEFAULT_MASTER_UPDATES_PATH)
        card = next(card for card in catalog["cards"] if card["key"] == "hero:100722")
        skill = next(row["after"] for row in card["skillUpgrades"]
                     if row["after"]["skillId"] == "1007205")
        self.assertEqual(skill["nameSource"], "审核暂译")
        self.assertEqual(skill["descriptionSource"], "审核暂译")
        for text in ("60%", "30%", "连击数", "5", "相邻"):
            self.assertIn(text, skill["description"])
        self.assertRegex(skill["description"], r"计量(?:槽)?\+1")
        self.assertRegex(skill["description"], r"(?:第1技能|技能1)")
        self.assertRegex(skill["description"], r"(?:不叠加|不(?:会)?重复)")
        for text in ("ゲージ+1", "コンボ数が5", "生存", "スキル1"):
            self.assertIn(text, skill["originalDescription"])

    def test_approved_batch_covers_current_and_tree_descriptions(self):
        catalog = build_catalog(DEFAULT_SNAPSHOT_DIR, master_updates_path=DEFAULT_MASTER_UPDATES_PATH)
        rows = [*catalog["skills"]]
        for upgrade in catalog["skillUpgrades"]:
            rows.extend([upgrade["before"], upgrade["after"]])
        self.assertEqual([row["skillId"] for row in rows if "日文" in row["descriptionSource"]], [])
        self.assertEqual([row["skillId"] for row in rows if row["nameSource"] == "日文原文"], [])
        fantasy = next(card for card in catalog["cards"] if card["key"] == "hero:111222")
        third = next(row for row in fantasy["skills"] if row["skillId"] == "1112204")
        self.assertTrue({"special:mirror-realm", "special:second-arrow"}.issubset(
            {term["id"] for term in third["statusTerms"]}
        ))

    def test_conche_translation_keeps_passive_counts_and_auto_behavior(self):
        catalog = build_catalog(
            DEFAULT_SNAPSHOT_DIR, master_updates_path=DEFAULT_MASTER_UPDATES_PATH,
        )
        cards = {card["key"]: card for card in catalog["cards"]}
        hero = {row["skillId"]: row for row in cards["hero:130513"]["skills"]}
        assistant = {row["skillId"]: row for row in cards["sidekick:130516"]["skills"]}
        for row in [*hero.values(), *assistant.values()]:
            self.assertEqual(row["nameSource"], "审核暂译")
            self.assertEqual(row["descriptionSource"], "审核暂译")
            self.assertTrue(row["originalDescription"])
        for text in ("生存", "3～4", "15%", "5", "30%", "不叠加"):
            self.assertIn(text, hero["1305101"]["description"])
        for text in ("3次", "+2", "6次"):
            self.assertIn(text, hero["1305104"]["description"])
        for text in ("5次", "+4", "6次", "2次行动", "健美", "View消耗量-1000"):
            self.assertIn(text, hero["1305103"]["description"])
        for text in ("60%", "1次行动", "注目", "奇数回合", "第2技能"):
            self.assertIn(text, assistant["3305106"]["description"])
        self.assertEqual(hero["1305104"]["viewCost"], 5000)
        self.assertEqual(hero["1305103"]["viewCost"], 7000)

    def build(self, directory, translations, localized=None, triggered=False, terms=None):
        fixtures.LahQuickrefTest()._write_snapshot(directory)
        hero_cards = json.loads((directory / "CardMaster-20260815").read_text(encoding="utf-8"))
        if triggered:
            for card in hero_cards.values():
                if card.get("cardName") == "アカシ":
                    card["reviewTriggeredSkillIds"] = [1001103]
        updates = directory / "updates.json"
        updates.write_text(json.dumps({
            "id": "reviewed", "baseSnapshotId": "20260815", "source": {},
            "heroCards": hero_cards, "sidekickCards": {}, "skills": {},
            "localized": localized or {}, "reviewedTranslations": translations,
            "reviewedStatusTerms": terms or {},
        }, ensure_ascii=False), encoding="utf-8")
        return build_catalog(
            directory, aliases_path=directory / "aliases.json",
            char_map_path=directory / "char_map.json", icon_dir=directory / "icons",
            master_updates_path=updates,
        )

    def test_approved_draft_is_distinct_from_official_chinese(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = self.build(Path(folder), {
                "SKILL_NAME_1001103": {"value": "已审名称", "reviewStatus": "approved"},
                "SKILL_DESCRIPTION_1001103": {"value": "已审数值110%。", "reviewStatus": "approved"},
                "SKILL_DESCRIPTION_1001101": {"value": "不能替代官中", "reviewStatus": "approved"},
                "SKILL_NAME_1001104": {"value": "尚未审核", "reviewStatus": "pending"},
            }, triggered=True)
            card = next(c for c in catalog["cards"] if c["originalName"] == "アカシ")
            skill = next(s for s in card["skills"] if s["skillId"] == "1001103")
            self.assertEqual(skill["description"], "已审数值110%。")
            self.assertEqual(skill["nameSource"], "审核暂译")
            self.assertEqual(skill["officialChineseAvailability"], "无官方简中（已审核暂译）")
            self.assertTrue(skill["originalDescription"])
            self.assertTrue(any(s["relation"] == "触发技能" for s in card["skills"]))
            official = next(s for s in card["skills"] if s["skillId"] == "1001101")
            self.assertEqual(official["descriptionSource"], "官方简中")
            self.assertNotEqual(official["description"], "不能替代官中")
            self.assertFalse(any(s["name"] == "尚未审核" for s in card["skills"]))
            self.assertIn("中文暂译（已审核；游戏尚无官方简中）", render_static_html(catalog))

    def test_supplemental_official_chinese_takes_priority(self):
        with tempfile.TemporaryDirectory() as folder:
            catalog = self.build(Path(folder), {
                "SKILL_DESCRIPTION_1001103": {"value": "过期暂译", "reviewStatus": "approved"},
            }, localized={"SKILL_DESCRIPTION_1001103": "本次官中已补齐。"})
            skill = next(s for s in catalog["skills"] if s["skillId"] == "1001103")
            self.assertEqual(skill["description"], "本次官中已补齐。")
            self.assertEqual(skill["descriptionSource"], "官方简中")
            self.assertNotIn("originalDescription", skill)

    def test_translated_text_relinks_official_and_reviewed_mechanics(self):
        term = {"id": "review-fixture-field", "name": "演坛", "description": "已审核场地效果。", "source": "审核暂译（官方公告机制）"}
        with tempfile.TemporaryDirectory() as folder:
            catalog = self.build(Path(folder), {
                "SKILL_DESCRIPTION_1001103": {"value": "附加演坛。解析值增加。", "reviewStatus": "approved"},
            }, terms={"1001103": [{**term, "sourceEvidence": {"rawHtmlPath": "E:\\private\\source.html"}}]})
            skill = next(s for s in catalog["skills"] if s["skillId"] == "1001103")
            self.assertIn(term, skill["statusTerms"])
            self.assertIn(term, catalog["statusTerms"])
            self.assertIn("审核暂译", skill["statusTermSources"])
            self.assertNotIn("E:\\private", json.dumps(catalog))


if __name__ == "__main__":
    unittest.main()
