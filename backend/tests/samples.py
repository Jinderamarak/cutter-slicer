"""Synthetic drawings that look like a pen on paper, with uneven light and noise."""

import cv2
import numpy as np

W, H = 1600, 1200


class Sheet:
    def __init__(self, width: int = W, height: int = H, pen: int = 5, ink: int = 50):
        self.image = np.full((height, width), 235, np.uint8)
        self.pen, self.ink = pen, ink

    def line(self, *points, closed=False):
        points = np.round(np.array(points, float) * 16).astype(np.int32)
        cv2.polylines(self.image, [points], closed, self.ink, self.pen, cv2.LINE_AA, 4)
        return self

    def circle(self, x, y, r, start=0.0, end=360.0):
        angles = np.radians(np.linspace(start, end, 200))
        return self.line(*np.column_stack([x + r * np.cos(angles), y + r * np.sin(angles)]))

    def photo(self, noise: float = 3, shade: float = 0.35) -> np.ndarray:
        height, width = self.image.shape
        light = 1 - shade * np.linspace(0, 1, width)[None, :] * np.linspace(0.4, 1, height)[:, None]
        random = np.random.default_rng(1).normal(0, noise, self.image.shape)
        grey = np.clip(self.image * light + random, 0, 255).astype(np.uint8)
        return np.dstack([grey] * 3)
