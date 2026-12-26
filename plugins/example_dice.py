"""A tiny example plugin. Jarvis asks your approval the first time it loads a plugin, and again if the file changes."""
import random


def roll_dice(sides: int = 6):
    """Roll a dice with the given number of sides and return the result."""
    return f"Rolled {random.randint(1, max(2, int(sides)))}"


TOOLS = [roll_dice]
