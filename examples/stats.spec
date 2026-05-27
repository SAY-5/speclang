module stats

step parse_numbers {
  inputs:  { text: string }
  outputs: { values: list }
  body: py "[int(t) for t in re.findall(r'-?\\d+', text)]"
}

step summarize {
  inputs:  { values: list }
  outputs: { total: number, count: number, mean: number }
  body: py "{'total': sum(values), 'count': len(values), 'mean': sum(values) / len(values)}"
}

procedure describe(text: string) -> dict {
  let values = parse_numbers(text=text);
  let report = summarize(values=values);
  return report;
}
