# Worked example: leaves in a finite tree

This elementary example illustrates how the dashboard displays a written proof. Let $T$ be a finite tree on $n \ge 2$ vertices.

## At least two leaves

Choose a longest simple path $P$. Each endpoint has a neighbor on $P$. Any additional neighbor would either extend $P$ or form a cycle with a segment of $P$. Both endpoints are leaves.

## When are there exactly two?

If a vertex lies outside $P$, choose a vertex $v$ at maximum distance from $P$. In a tree there is a unique path from $v$ to $P$. Every neighbor other than the first vertex on that path would have distance one greater. Thus $v$ is another leaf, distinct from both endpoints of $P$.

Consequently, a tree with exactly two leaves consists of the path $P$. Conversely, the two endpoints of any path on at least two vertices have degree one and every interior vertex has degree two. In particular, the statement includes the single-edge tree.

$$
\#\{v\in V(T):\deg_T(v)=1\}=2 \quad\Longleftrightarrow\quad T\text{ is a path.}
$$
