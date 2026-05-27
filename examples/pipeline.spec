module pipeline

step load_a {
  inputs:  { n: number }
  outputs: { rows: list }
  body: py "list(range(n))"
}

step load_b {
  inputs:  { n: number }
  outputs: { rows: list }
  body: py "list(range(n, n * 2))"
}

step merge {
  inputs:  { left: list, right: list }
  outputs: { merged: list }
  body: py "sorted(left + right)"
}

step total {
  inputs:  { items: list }
  outputs: { sum: number }
  body: py "sum(items)"
}

procedure combine(n: number) -> number {
  parallel {
    let a = load_a(n=n);
    let b = load_b(n=n);
  }
  let merged = merge(left=a, right=b);
  let s = total(items=merged);
  return s;
}
