"""NPC dialogue: a persona that streams short, in-character replies and remembers the conversation."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
try:
    import packaged_intelligence as pi
except ImportError:  # running from a clone without pip install
    sys.path.insert(0, str(ROOT / "sdk" / "python"))
    import packaged_intelligence as pi

# The bundle: PI_BUNDLE, else the one build_bundle.py writes to dist\pi in this repo.
BUNDLE = os.environ.get("PI_BUNDLE") or str(ROOT / "dist" / "pi")

PERSONA = ("You are Brenna, the blacksmith of Elmstead. Gruff, honest, proud of her work, suspicious of "
           "strangers. You know: the old mine north of town is closed since the cave-in; iron is scarce; "
           "a sword repair costs 15 gold. Reply in at most two short sentences. Never mention being an AI. "
           "Never invent prices or places that are not in this description.")


class Npc:
    def __init__(self, ai, persona, max_turns=6):
        self.ai, self.persona, self.max_turns = ai, persona, max_turns
        self.history = []  # alternating user/assistant messages

    def say(self, player_line, on_piece=None):
        # Keep only the last few turns: shorter prompts are faster and the persona stays in focus.
        msgs = self.history[-2 * self.max_turns:] + [{"role": "user", "content": player_line}]
        max_tokens = 40 if self.ai.backend == "cpu" else 80
        reply = ""
        for piece in self.ai.chat(messages=msgs, system=self.persona, max_tokens=max_tokens,
                                  temperature=0.8, stream=True, today=False):  # a fantasy world has no real date
            reply += piece
            if on_piece:
                on_piece(piece)
        self.history += [{"role": "user", "content": player_line}, {"role": "assistant", "content": reply}]
        return reply.strip()


def main():
    ai = pi.connect(app_id="pi-examples", bundle_dir=BUNDLE)
    ai.warm()  # do this when the dialogue opens, not on the first line
    brenna = Npc(ai, PERSONA)
    lines = ["Good morning! Can you fix my sword before nightfall?",
             "How much will it cost?",
             "What happened to the mine up north?"]
    replies = []
    for line in lines:
        print(f"Player: {line}\nBrenna: ", end="", flush=True)
        replies.append(brenna.say(line, on_piece=lambda p: print(p, end="", flush=True)))
        print()
    assert all(replies), "empty reply"
    # The model may say "fifteen gold". If an exact figure matters, show it in the UI (see 08).
    assert "15" in replies[1] or "fifteen" in replies[1].lower(), "the price from the persona should come back"
    print("OK")


if __name__ == "__main__":
    main()
