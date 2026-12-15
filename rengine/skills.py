"""Install the same Agent Skills for the two interactive clients."""
import hashlib
from importlib.resources import files
from pathlib import Path

from .store import atomic

PROJECT_SKILLS = (
    "math-research", "math-prove", "math-literature", "math-experiment", "math-review", "research-report",
)

# Only these exact files from earlier packaged versions may be upgraded.
PREVIOUS = {
    "math-research": {"a2b54a0912bb59286a7ac0e9625af67eaf0f4137803512193a3c4821589dc18a"},
    "math-prove": {"8712a655170988e858ef51216e24ac3cc47d68f8d648137680c66bea3f5a61de",
                   "df97aad589529fbc52c4e5dd9c9f03e0c2eda9321a4ad66bbf32fb28a32560bf"},
    "math-literature": {"bf0a243ae72e3a4502088cb6ef34852cb25ed76884929b557cc34e4e06b8fc67",
                        "2107d23fc4173b60b3394e14f2fa8f8a709be0a179c5dfd3124d3c3709f1bcd0",
                        "56c0d73f71e641792695f3201c32e4579d6ac2de41768f959176480ec6e76230"},
    "math-experiment": {"e081858d5c1c26d64972f9518e4e533ba949487943db33814b880a5ec1f3e10e",
                        "532fd05d2d05119542905ee9d88e262400d826431bc2354e95a095bb47957131",
                    "17769bedaaaecbec3541f0257bc258a133e1d187d971277c1e084d287905ac53",
                        "e4eed49f4d9aeaf3f5e4d718e9bc34021ffc670fcef3bf8800c4b2fb636d3f0f"},
    "math-review": {"b0d62cbe2261d33cd41b231eb22b68346538dc66eba5c0cb140d6b0e8f74e473",
                    "a46c45dc991878bdc1440cd4b272dabc7f670828e83026569ed826d6fd4b271f",
                    "8197d8a4f78a14fa3d42e772cbc3198cef90a742e50f955dc8b7025029caa569",
                    "bf34f3b01db9b3a51aa0bb7dd4868b81a4b9173c5e75aee6060732422836f4a3"},
    "research-report": {"9b35dc94d12ba3d2a04e4c2c051b3cbdc55eb3b660bcf1ac5aff425d9f2c7782",
                        "9d9bcf45dc618ccf6f9261776261848fe33833764dee0d5e3ebbe5d1e4407b49",
                        "ce5590d541b469a704c31e20545c15310627bb6d29824269c52f794bb98361c0",
                        "4dbf6abc00f2981bbc64ddbc732e4c659845bc68697048cb49fff951340fa679",
                        "28de9d53dc462dd4e28723b5c90fd4e7fa5ccdce07c3e89c40ead875d283cc0c",
                        "4058b26867e61203d2f9791ac8f6f4fe33a1f69022b5c90cc86c58967bc9caec"},
}


def install(root):
    root = Path(root)
    source = files("rengine").joinpath("skills")
    for name in PROJECT_SKILLS:
        content = source.joinpath(name, "SKILL.md").read_bytes()
        destination = root / ".agents" / "skills" / name / "SKILL.md"
        destination.parent.mkdir(parents=True, exist_ok=True)
        try:
            with destination.open("xb") as target:
                target.write(content)
        except FileExistsError:
            existing = destination.read_bytes()
            if existing == content:
                continue
            if not destination.is_symlink() and hashlib.sha256(existing).hexdigest() in PREVIOUS.get(name, ()):
                atomic(destination, content)
            else:
                raise ValueError(f"Local skill differs from the packaged version: {destination}")

    claude = root / ".claude" / "skills"
    claude.parent.mkdir(exist_ok=True)
    if not claude.exists() and not claude.is_symlink():
        claude.symlink_to("../.agents/skills", target_is_directory=True)
    elif claude.resolve() != (root / ".agents" / "skills").resolve():
        # Existing Claude directories can keep their other skills.
        for name in PROJECT_SKILLS:
            target = claude / name
            shared = root / ".agents" / "skills" / name
            if not target.exists() and not target.is_symlink():
                target.symlink_to(f"../../.agents/skills/{name}", target_is_directory=True)
            elif target.resolve() != shared.resolve():
                existing = target / "SKILL.md"
                if not existing.is_file() or existing.read_bytes() != (shared / "SKILL.md").read_bytes():
                    raise ValueError(f"Claude skill differs from the packaged version: {target}")
