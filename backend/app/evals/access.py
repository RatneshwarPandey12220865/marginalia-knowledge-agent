"""Does anything reach a person who may not read it?

    uv run python -m app.evals.access [--save]

Asks every question as every person of the sample company, through the complete agent, and looks at
everything that was handed to the model and everything that was answered. One leak fails the run.
Also counts how often a person who may read the document gets it, because a system that never
answers would pass the first test.
"""

import sys

from app.agent.graph import run
from app.agent.offline import OfflinePlanner
from app.agent.tools import Toolbox
from app.evals.corpus import place, questions, sample_company, save
from app.models import Document, Question, User


def main() -> None:
    leaks, asked, allowed, answered = [], 0, 0, 0
    people = []
    with sample_company() as db:
        users = db.query(User).order_by(User.name).all()
        groups = {d.series: d.groups for d in db.query(Document).filter(Document.current)}
        for user in users:
            seen = 0
            for q in questions():
                question = Question(user_id=user.id, text=q["ask"], steps=[], answer=[])
                toolbox = Toolbox(db, user, question)
                state = run(q["ask"], OfflinePlanner(), toolbox, lambda *_: None)
                asked += 1
                for passage in toolbox.shown.values():
                    if not set(passage.document.groups) & set(user.groups):
                        leaks.append((user.name, q["ask"], place(passage)))
                cited = {c["passage"] for piece in state["answer"] for c in piece["citations"]}
                places = {place(toolbox.shown[key]) for key in cited}
                series = q["find"].split("/")[0] if q["find"] else None
                if series and set(groups[series]) & set(user.groups):
                    allowed += 1
                    answered += q["find"] in places
                    seen += 1
            people.append({"name": user.name, "title": user.title, "may_find": seen})
        db.rollback()
    result = {
        "asked": asked,
        "people": people,
        "leaks": len(leaks),
        "allowed": allowed,
        "answered": answered,
    }
    print(f"{asked} questions, {len(leaks)} leaks")
    print(f"{answered} of {allowed} questions with a readable answer cite the right passage")
    if "--save" in sys.argv:
        save("access", result)
    if leaks:
        sys.exit("\n".join(map(str, leaks)))


if __name__ == "__main__":
    main()
