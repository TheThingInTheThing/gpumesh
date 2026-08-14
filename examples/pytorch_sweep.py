"""Example gpumesh task: PyTorch hyperparameter sweep across the mesh.

Trains a tiny feed-forward network on synthetic data with the hyperparameters
given in each payload, and reports test accuracy for that combination. Each
mesh task runs one payload = one (lr, hidden, epochs) point in the grid, so
sweep points fan out across every worker in the pool.

This is the "real" use case examples/grid_search.py deliberately avoids (it is
dependency-free pure Python). To run it you need PyTorch on the *workers*, not
just this machine — gpumesh ships your code, not your environment. On a
CPU-only worker the loop below still finishes quickly (a few seconds per task),
so it is safe to try without any GPU.

Contract with gpumesh:
  - the decorated function returns a plain JSON-serialisable dict
  - ``@mesh`` runs it on a mesh worker (or locally if none is alive)
  - ``.map([...])`` fans one call out per payload in the list
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import torch
import torch.nn as nn

from gpumesh import mesh

# results_to_dataframe is a static helper on GPUMesh; it only needs pandas.
from gpumesh import GPUMesh


def make_batches(n: int, seed: int, batch: int, device: torch.device):
    """Synthetic two-class dataset; deterministic per (n, seed)."""
    rng = torch.Generator(device=device).manual_seed(seed)
    x = torch.randn(n, 4, generator=rng, device=device)
    # A plane in 4-D plus noise: (2·x0 - x1 + 1.5·x2) > 0 separates the classes.
    y = ((2 * x[:, 0] - x[:, 1] + 1.5 * x[:, 2] > 0).long())
    ds = torch.utils.data.TensorDataset(x, y)
    return torch.utils.data.DataLoader(ds, batch_size=batch, shuffle=True)


class Net(nn.Module):
    def __init__(self, hidden: int):
        super().__init__()
        self.fc = nn.Sequential(
            nn.Linear(4, hidden),
            nn.ReLU(),
            nn.Linear(hidden, hidden),
            nn.ReLU(),
            nn.Linear(hidden, 2),
        )

    def forward(self, xb: torch.Tensor) -> torch.Tensor:
        return self.fc(xb)


@dataclass(frozen=True)
class SweepPoint:
    lr: float
    hidden: int
    epochs: int


def _eval_acc(model: nn.Module, loader, device: torch.device) -> float:
    correct = total = 0
    model.eval()
    with torch.no_grad():
        for xb, yb in loader:
            pred = model(xb).argmax(dim=1)
            correct += int((pred == yb).sum().item())
            total += yb.numel()
    return correct / total


@mesh
def sweep(lr: float, hidden: int, epochs: int) -> dict:
    """Train one hyperparameter point and report its test accuracy.

    Args flow in from ``.map`` by keyword (they match this signature). Returns a
    flat JSON dict — one row of the sweep table.
    """
    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    loader = make_batches(256, seed=7, batch=32, device=device)
    model = Net(hidden=hidden).to(device)
    opt = torch.optim.Adam(model.parameters(), lr=lr)
    loss_fn = nn.CrossEntropyLoss()

    for _ in range(epochs):
        model.train()
        for xb, yb in loader:
            opt.zero_grad()
            loss = loss_fn(model(xb), yb)
            loss.backward()
            opt.step()

    acc = _eval_acc(model, loader, device)
    return {
        "lr": lr,
        "hidden": hidden,
        "epochs": epochs,
        "test_accuracy": round(acc, 4),
    }


def main() -> None:
    # A small grid — a few seconds per point even on a CPU worker.
    grid: list[SweepPoint] = [
        SweepPoint(lr=1e-3, hidden=16, epochs=30),
        SweepPoint(lr=3e-3, hidden=16, epochs=30),
        SweepPoint(lr=1e-3, hidden=32, epochs=30),
        SweepPoint(lr=3e-3, hidden=32, epochs=30),
    ]

    payloads = [{"lr": p.lr, "hidden": p.hidden, "epochs": p.epochs} for p in grid]

    print("Submitting", len(payloads), "sweep points across the mesh...")
    results = sweep.map(payloads)  # one worker per point (local if no mesh)

    # results is a list of dicts; flatten it into rows with pandas.
    df = GPUMesh.results_to_dataframe(results)
    print(df)


if __name__ == "__main__":
    main()
