"""Default recall shows only active approved lessons. Old databases remain read-only."""


def active_lessons(db,archive=False):
    prefix="archive." if archive else ""
    if not db.execute("SELECT 1 FROM "+prefix+"sqlite_master WHERE type='table' AND name='production_journal'").fetchone():
        return "kind!='production-lesson'"
    return f"""(kind!='production-lesson' OR (
              EXISTS(SELECT 1 FROM {prefix}production_journal j WHERE j.id=experiences.id AND j.record=experiences.body
                      AND json_extract(j.record,'$.state')='accepted')
              AND NOT EXISTS (SELECT 1 FROM {prefix}production_journal t WHERE t.previous=experiences.id)))"""
