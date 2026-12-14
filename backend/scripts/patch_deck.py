import pathlib

p = pathlib.Path("app/services/deck_builder.py")
s = p.read_text(encoding="utf-8")
s = s.replace(
    'SlideElement(id=_el_id(), type="heading", text=title, x=8, y=30, w=84, h=18, align="center"),',
    'SlideElement(id=_el_id(), type="heading", text=title, x=8, y=30, w=84, h=18, align="center", claim_exempt=True),',
)
s = s.replace(
    """                x=8,
                y=50,
                w=84,
                h=10,
                align="center",
            ),""",
    """                x=8,
                y=50,
                w=84,
                h=10,
                align="center",
                claim_exempt=True,
            ),""",
)
s = s.replace(
    """                x=8,
                y=62,
                w=84,
                h=8,
                align="center",
            ),""",
    """                x=8,
                y=62,
                w=84,
                h=8,
                align="center",
                claim_exempt=True,
            ),""",
)
s = s.replace(
    """    if learning_objectives:
        element = _bullets_element(
            [obj.strip() for obj in learning_objectives if obj.strip()][:8], []
        )""",
    """    if learning_objectives:
        element = _bullets_element(
            [obj.strip() for obj in learning_objectives if obj.strip()][:8], []
        )
        element.claim_exempt = True""",
)
s = s.replace(
    """                            x=10,
                            y=38,
                            w=80,
                            h=16,
                            align="center",
                        ),""",
    """                            x=10,
                            y=38,
                            w=80,
                            h=16,
                            align="center",
                            claim_exempt=True,
                        ),""",
)
s = s.replace(
    """                            x=10,
                            y=56,
                            w=80,
                            h=8,
                            align="center",
                        ),""",
    """                            x=10,
                            y=56,
                            w=80,
                            h=8,
                            align="center",
                            claim_exempt=True,
                        ),""",
)
p.write_text(s, encoding="utf-8")
print("claim_exempt count:", s.count("claim_exempt=True"))
