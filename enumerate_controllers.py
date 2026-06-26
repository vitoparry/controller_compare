"""
enumerate_controllers.py
Prints a table of all connected joysticks/gamepads with index, name, GUID,
axis count, button count, and hat count.  Run this first to know which
index to pass to profile.py.
"""

import sys
import pygame


def enumerate_all():
    pygame.init()
    pygame.display.set_mode((1, 1))  # SDL needs a surface to deliver events on Windows
    pygame.joystick.init()

    count = pygame.joystick.get_count()
    print(f"\nFound {count} controller(s)\n")

    if count == 0:
        print("No controllers detected.  Plug in a controller and try again.")
        return []

    controllers = []
    fmt = "{:<5} {:<40} {:<38} {:>5} {:>7} {:>5}"
    header = fmt.format("Idx", "Name", "GUID", "Axes", "Buttons", "Hats")
    print(header)
    print("-" * len(header))

    for i in range(count):
        joy = pygame.joystick.Joystick(i)
        info = {
            "index": i,
            "name": joy.get_name(),
            "guid": joy.get_guid(),
            "axes": joy.get_numaxes(),
            "buttons": joy.get_numbuttons(),
            "hats": joy.get_numhats(),
        }
        controllers.append(info)
        print(fmt.format(
            i,
            info["name"][:40],
            info["guid"],
            info["axes"],
            info["buttons"],
            info["hats"],
        ))

    # Warn about duplicate GUIDs (ghost/composite devices)
    guids = [c["guid"] for c in controllers]
    seen = set()
    for c in controllers:
        g = c["guid"]
        if guids.count(g) > 1 and g not in seen:
            seen.add(g)
            print(f"\n  WARNING: GUID {g} appears more than once — possible ghost/composite device.")

    print()
    return controllers


if __name__ == "__main__":
    enumerate_all()
    pygame.quit()
