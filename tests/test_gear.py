"""Offline inventory, hidden UI and optional local PoB2 engine regression."""
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build

# Synthetic build only. Do not distribute a real player's XML.
BUILD = """<PathOfBuilding2>
<Build className="Ranger" level="75" mainSocketGroup="1" targetVersion="0_1" viewMode="TREE" characterLevelAutoMode="false"/>
<Items activeItemSet="1" weaponSet="1">
<Item id="1">Rarity: RARE
Example Bow
Dualstring Bow
Quality: 20
Sockets: S S
Rune: Greater Iron Rune
Rune: Greater Iron Rune
Implicits: 0
90% increased Physical Damage</Item>
<Item id="2">Rarity: RARE
Example Mask
Solid Mask
Quality: 10
Sockets: S
Rune: Greater Storm Rune
Implicits: 0
+30 to maximum Life</Item>
<Item id="3">Rarity: NORMAL
Sapphire Ring</Item>
<Item id="4">Rarity: NORMAL
Ruby Ring</Item>
<ItemSet id="1" weaponSet="1">
<Slot name="Weapon 1" itemId="1"/>
<Slot name="Helmet" itemId="2"/>
<Slot name="Ring 1" itemId="3"/>
<Slot name="Ring 2" itemId="4"/>
</ItemSet>
</Items>
<Skills activeSkillSet="1"><SkillSet id="1">
<Skill enabled="true" mainActiveSkill="1" set1="true" slot="Weapon 1" source="Default Attack">
<Gem enabled="true" gemId="Metadata/Items/Gem/SkillGemPlayerDefaultBow" level="10" nameSpec="Bow Shot" quality="0" skillId="MeleeBowPlayer" variantId="PlayerDefaultBow"/>
</Skill></SkillSet></Skills>
</PathOfBuilding2>"""


@unittest.skipUnless(os.name == "nt", "Requires Windows and .NET Framework")
class EquipmentTests(unittest.TestCase):
    def test_gear(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            exe = root / "checks.exe"
            build.gear_tool(exe, test=True)
            args = [exe, root]
            if os.environ.get("POB2_TEST_HOME"):
                xml = root / "example.xml"
                xml.write_text(BUILD, encoding="utf-8")
                args.extend([os.environ["POB2_TEST_HOME"], xml])
            result = subprocess.run(args, capture_output=True, timeout=120, creationflags=subprocess.CREATE_NO_WINDOW)
            self.assertEqual(result.returncode, 0, (result.stdout + result.stderr).decode("utf8", "replace"))
            self.assertTrue((root / "desk.png").is_file())
            if os.environ.get("POB2_TEST_HOME"):
                result = subprocess.run([sys.executable, "-B", ROOT / "tests/gear_import.py",
                                         os.environ["POB2_TEST_HOME"], root],
                                        capture_output=True, timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
                self.assertEqual(result.returncode, 0, (result.stdout + result.stderr).decode("utf8", "replace"))
