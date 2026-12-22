"""Start the manager separately. Run the API from the same working directory."""

from fastapi import FastAPI

from portable_pg import Manager

app = FastAPI()
pg = Manager(".portable-pg")


@app.get("/scores")
def scores():
    with pg.connect("research", "reader") as c:
        return [
            {"cohort": name, "gain": float(gain)}
            for name, gain in c.execute("SELECT cohort,gain FROM demo_scores ORDER BY cohort")
        ]
