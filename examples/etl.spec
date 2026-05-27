module etl

step fetch_users {
  inputs:  { count: number }
  outputs: { rows: list }
  body: py "[[i, 'user_' + str(i)] for i in range(count)]"
}

step transform {
  inputs:  { rows: list }
  outputs: { records: list }
  body: py "[{'id': r[0], 'name': r[1].title()} for r in rows]"
}

procedure daily_etl(count: number) -> list {
  let rows = fetch_users(count=count);
  let recs = transform(rows=rows);
  return recs;
}
