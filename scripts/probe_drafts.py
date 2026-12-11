"""Temporary, read only: print the tweet drafts of the last 8 days (step 1, baseline review)."""
import os
from google.cloud import bigquery

project = os.environ.get("BQ_PROJECT", "football-model-494509")
client = bigquery.Client(project=project)
sql = f"""
SELECT run_date, `rank`, ROUND(score, 2) AS score, type, league, entity, length, text
FROM `{project}.football_tweets.drafts`
WHERE run_date >= DATE_SUB(CURRENT_DATE(), INTERVAL 8 DAY)
ORDER BY run_date DESC, `rank`
"""
job = client.query(sql, job_config=bigquery.QueryJobConfig(maximum_bytes_billed=200 * 1024**2))
rows = list(job.result())
for r in rows:
    print(f"=== {r.run_date} #{r.rank} {r.type} {r.league} score={r.score} len={r.length} [{r.entity}]")
    print(r.text)
print(f"\n{len(rows)} drafts; {job.total_bytes_billed / 1024**2:.1f} MiB billed")
