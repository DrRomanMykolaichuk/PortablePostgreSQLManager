"""Run in an empty workspace. Synthetic data only."""

from portable_pg import Manager


def main():
    pg = Manager(".portable-pg")
    running = pg.status()["state"] == "running"
    try:
        pg.start().create("research")
        with pg.connect("research") as c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS demo_scores (cohort text PRIMARY KEY, gain numeric)"
            )
            c.execute("INSERT INTO demo_scores VALUES ('A',22.0),('B',7.8) ON CONFLICT DO NOTHING")
        with pg.connect("research", "reader") as c:
            print(c.execute("SELECT cohort,gain FROM demo_scores ORDER BY cohort").fetchall())
    finally:
        if not running:
            pg.stop()


if __name__ == "__main__":
    main()
