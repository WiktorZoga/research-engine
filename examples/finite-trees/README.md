# Finite-tree example

[PROBLEM.md](PROBLEM.md) is a self-contained exercise for trying the research workflow. It requires no network search or external mathematical data.

From the repository root, prepare a project and open its workspace without starting a model:

```bash
lab=$(mktemp -d)
project="$lab/finite-trees"
rengine new "$project" examples/finite-trees/PROBLEM.md
git -C "$project" add .
git -C "$project" commit -m 'Record the finite-tree problem'
rengine open --root "$lab" --project "$project"
```

To display the worked example in Reports, publish its Markdown from a separate
terminal at the repository root:

```bash
rengine report "$project" --publish examples/finite-trees/WORKED_EXAMPLE.md
```
