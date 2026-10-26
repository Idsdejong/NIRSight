"""GRU-D model and training loop for irregular or artifact-masked fNIRS data."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass

import numpy as np
import torch
from torch import nn


class GRUD(nn.Module):
    """GRU-D with trainable input and hidden-state decay.

    Inputs are time-major tensors shaped ``(batch, time, channels)``. Fully
    observed data are supported; masks and deltas keep the model extensible to
    artifact-corrupted recordings.
    """

    def __init__(
        self,
        input_size: int = 96,
        hidden_size: int = 64,
        n_classes: int = 5,
        dropout: float = 0.3,
    ) -> None:
        super().__init__()
        self.input_size = input_size
        self.hidden_size = hidden_size
        self.input_decay_weight = nn.Parameter(torch.zeros(input_size))
        self.input_decay_bias = nn.Parameter(torch.zeros(input_size))
        self.hidden_decay = nn.Linear(input_size, hidden_size)
        self.gru_cell = nn.GRUCell(input_size * 2, hidden_size)
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(hidden_size, n_classes)
        self.register_buffer("input_mean", torch.zeros(input_size))

    def set_input_mean(self, mean: torch.Tensor | np.ndarray) -> None:
        """Set the normalized population mean used for missing-value decay."""

        value = torch.as_tensor(mean, dtype=self.input_mean.dtype, device=self.input_mean.device)
        if value.shape != self.input_mean.shape:
            raise ValueError(f"input mean must have shape {tuple(self.input_mean.shape)}")
        self.input_mean.copy_(value)

    def forward(
        self,
        values: torch.Tensor,
        mask: torch.Tensor | None = None,
        delta: torch.Tensor | None = None,
    ) -> torch.Tensor:
        if values.ndim != 3 or values.shape[-1] != self.input_size:
            raise ValueError("values must have shape (batch, time, input_size)")
        if mask is None:
            mask = torch.ones_like(values)
        if delta is None:
            delta = torch.zeros_like(values)
        if mask.shape != values.shape or delta.shape != values.shape:
            raise ValueError("values, mask, and delta must have identical shapes")

        batch_size = values.shape[0]
        hidden = values.new_zeros((batch_size, self.hidden_size))
        last_value = self.input_mean.unsqueeze(0).expand(batch_size, -1)

        for time_index in range(values.shape[1]):
            value_t = values[:, time_index, :]
            mask_t = mask[:, time_index, :]
            delta_t = delta[:, time_index, :]
            gamma_x = torch.exp(
                -torch.relu(delta_t * self.input_decay_weight + self.input_decay_bias)
            )
            gamma_h = torch.exp(-torch.relu(self.hidden_decay(delta_t)))
            imputed = mask_t * value_t + (1.0 - mask_t) * (
                gamma_x * last_value + (1.0 - gamma_x) * self.input_mean
            )
            hidden = gamma_h * hidden
            hidden = self.gru_cell(torch.cat((imputed, mask_t), dim=-1), hidden)
            last_value = mask_t * value_t + (1.0 - mask_t) * last_value

        return self.classifier(self.dropout(hidden))


@dataclass(slots=True)
class TrainingHistory:
    train_loss: list[float]
    validation_loss: list[float]
    validation_accuracy: list[float]
    best_epoch: int


class GRUDTrainer:
    """Adam training with LR scheduling and early stopping."""

    def __init__(
        self,
        model: GRUD,
        *,
        learning_rate: float = 1e-3,
        weight_decay: float = 1e-4,
        patience: int = 12,
        device: str | torch.device | None = None,
    ) -> None:
        if patience < 1:
            raise ValueError("patience must be positive")
        selected_device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.device = torch.device(selected_device)
        self.model = model.to(self.device)
        self.optimizer = torch.optim.Adam(
            self.model.parameters(), lr=learning_rate, weight_decay=weight_decay
        )
        self.scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
            self.optimizer, mode="min", factor=0.5, patience=max(2, patience // 3)
        )
        self.criterion = nn.CrossEntropyLoss()
        self.patience = patience
        self.history = TrainingHistory([], [], [], best_epoch=-1)

    def _move_batch(self, batch):
        return tuple(item.to(self.device) for item in batch)

    def _train_epoch(self, loader) -> float:
        self.model.train()
        total_loss = 0.0
        total_samples = 0
        for batch in loader:
            values, mask, delta, labels = self._move_batch(batch)
            self.optimizer.zero_grad(set_to_none=True)
            loss = self.criterion(self.model(values, mask, delta), labels)
            loss.backward()
            nn.utils.clip_grad_norm_(self.model.parameters(), max_norm=5.0)
            self.optimizer.step()
            total_loss += float(loss.detach()) * len(labels)
            total_samples += len(labels)
        return total_loss / max(total_samples, 1)

    @torch.no_grad()
    def _evaluate(self, loader) -> tuple[float, float]:
        self.model.eval()
        total_loss = 0.0
        correct = 0
        total_samples = 0
        for batch in loader:
            values, mask, delta, labels = self._move_batch(batch)
            logits = self.model(values, mask, delta)
            total_loss += float(self.criterion(logits, labels)) * len(labels)
            correct += int((logits.argmax(dim=1) == labels).sum())
            total_samples += len(labels)
        return total_loss / max(total_samples, 1), correct / max(total_samples, 1)

    def fit(self, train_loader, validation_loader, *, max_epochs: int = 100) -> TrainingHistory:
        """Fit until ``max_epochs`` or validation-loss early stopping."""

        if max_epochs < 1:
            raise ValueError("max_epochs must be positive")
        best_loss = float("inf")
        best_state = deepcopy(self.model.state_dict())
        epochs_without_improvement = 0
        self.history = TrainingHistory([], [], [], best_epoch=-1)

        for epoch in range(max_epochs):
            train_loss = self._train_epoch(train_loader)
            validation_loss, validation_accuracy = self._evaluate(validation_loader)
            self.scheduler.step(validation_loss)
            self.history.train_loss.append(train_loss)
            self.history.validation_loss.append(validation_loss)
            self.history.validation_accuracy.append(validation_accuracy)

            if validation_loss < best_loss - 1e-6:
                best_loss = validation_loss
                best_state = deepcopy(self.model.state_dict())
                self.history.best_epoch = epoch
                epochs_without_improvement = 0
            else:
                epochs_without_improvement += 1
                if epochs_without_improvement >= self.patience:
                    break

        self.model.load_state_dict(best_state)
        return self.history

    def fit_fixed(self, train_loader, *, epochs: int) -> list[float]:
        """Fit a fixed number of epochs, used when retraining on the full cohort."""

        if epochs < 1:
            raise ValueError("epochs must be positive")
        losses = []
        for _ in range(epochs):
            losses.append(self._train_epoch(train_loader))
        return losses

    @torch.no_grad()
    def predict(self, loader) -> np.ndarray:
        self.model.eval()
        predictions = []
        for batch in loader:
            values, mask, delta, _ = self._move_batch(batch)
            predictions.append(self.model(values, mask, delta).argmax(dim=1).cpu().numpy())
        if not predictions:
            return np.empty(0, dtype=np.int64)
        return np.concatenate(predictions).astype(np.int64, copy=False)
