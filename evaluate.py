"""Small reproducible retrieval evaluation on author-written summaries of NASA fact pages."""
from rag.passages import select_passages

CORPUS = {
    "mercury": "Mercury is closest to the Sun. A Mercury orbit takes 88 Earth days.",
    "venus": "Venus rotates in the opposite direction to Earth. Its thick atmosphere traps heat through a powerful greenhouse effect.",
    "mars": "Mars has two moons named Phobos and Deimos. Iron oxides give its soil a reddish color.",
    "neptune": "Neptune needs about 165 Earth years to orbit the Sun. Strong winds sweep its atmosphere.",
}
QUESTIONS = [
    ("Which planet has moons Phobos and Deimos?", "mars"),
    ("Which planet has an 88 Earth day orbit?", "mercury"),
    ("Where does the greenhouse effect trap heat?", "venus"),
    ("Where are the strong winds?", "neptune"),
    ("Which planet has reddish soil?", "mars"),
    ("Which planet rotates in the opposite direction?", "venus"),
    ("Which planet is closest to the Sun?", "mercury"),
    ("Which planet orbits in about 165 Earth years?", "neptune"),
]


def evaluate():
    sources = [dict(id=planet, title=planet.title(), abstract=passage,
                    url=f"https://science.nasa.gov/{planet}/facts/") for planet, passage in CORPUS.items()]
    rows = []
    for question, expected in QUESTIONS:
        chosen = select_passages(question, sources)[0]["id"]
        rows.append((question, expected, chosen))
    return rows


def model_evaluation(username):
    from getpass import getpass
    from agents.fact_checker import check_claim, verdict
    from database.accounts import authenticate
    from database.policy import acting_as

    user = authenticate(username, getpass("Account password: "), getpass("Authenticator code (or Enter): "))
    if not user:
        raise SystemExit("Sign-in failed.")
    sources = [dict(id=p,title=p,abstract=t) for p,t in CORPUS.items()]
    # Expected labels stay out of the model request.
    cases = [
        ("Mercury completes an orbit in 88 Earth days.", "supported by retrieved evidence"),
        ("Mercury completes an orbit in 165 Earth years.", "contradicted"),
        ("Phobos and Deimos orbit Mars.", "supported by retrieved evidence"),
        ("Mars has only one moon.", "contradicted"),
        ("Neptune's atmosphere contains exactly 12 percent methane.", "unsupported"),
        ("A spacecraft visited Venus in 2021.", "unsupported"),
    ]
    correct = 0
    with acting_as(user[0]):
        for claim, expected in cases:
            passages = select_passages(claim,sources)
            result = verdict(claim,check_claim(claim,passages),passages)
            correct += result["status"] == expected
            print(f"{claim} | expected {expected} | returned {result['status']}")
    print(f"Model verdict accuracy on the frozen six-claim sample: {correct}/{len(cases)}")


if __name__ == "__main__":
    import argparse
    cli = argparse.ArgumentParser()
    cli.add_argument("--live-model", metavar="USERNAME", help="Run six model requests using this account's allowance.")
    args = cli.parse_args()
    if args.live_model:
        model_evaluation(args.live_model)
        raise SystemExit(0)
    rows = evaluate()
    for q, target, chosen in rows:
        print(f"{q} | expected {target} | retrieved {chosen}")
    print(f"Top-1 source retrieval: {sum(t==c for _,t,c in rows)}/{len(rows)}")
