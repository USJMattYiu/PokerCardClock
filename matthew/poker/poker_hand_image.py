import argparse
import random
from typing import List, Tuple

from PIL import Image, ImageDraw, ImageFont


Card = Tuple[str, str]  # (rank, suit)


# Card rendering config (tweak if you want a different look)
CARD_WIDTH = 140
CARD_HEIGHT = 200
CARD_MARGIN = 20
BACKGROUND_COLOR = (10, 20, 60)  # dark blue
CARD_COLOR = (255, 255, 255)
CARD_OUTLINE = (0, 0, 0)

RANKS = ["A", "K", "Q", "J", "10", "9", "8", "7", "6", "5", "4", "3", "2"]
SUITS = ["♠", "♥", "♦", "♣"]
SUIT_COLORS = {
    "♠": (0, 0, 0),
    # Clubs in green
    "♣": (0, 140, 0),
    "♥": (200, 0, 0),
    # Diamonds in yellow
    "♦": (235, 200, 0),
}


def get_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a TTF font if available; otherwise fall back to Pillow's default font."""
    for candidate in ("Arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(candidate, size)
        except Exception:
            pass
    return ImageFont.load_default()


def text_size(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont) -> tuple[int, int]:
    """Get (width, height) for text, using a method compatible with newer Pillow versions."""
    try:
        left, top, right, bottom = draw.textbbox((0, 0), text, font=font)
        return right - left, bottom - top
    except Exception:
        # Older Pillow fallback
        return draw.textsize(text, font=font)


def create_deck() -> List[Card]:
    return [(rank, suit) for suit in SUITS for rank in RANKS]


def deal_random_hand(num_cards: int, seed: int | None = None) -> List[Card]:
    if not (2 <= num_cards <= 52):
        raise ValueError("num_cards must be between 2 and 52 (inclusive).")
    rng = random.Random(seed)
    deck = create_deck()
    return rng.sample(deck, num_cards)


def draw_card(draw: ImageDraw.ImageDraw, top_left: tuple[int, int], card: Card) -> None:
    x, y = top_left
    rank, suit = card
    suit_color = SUIT_COLORS[suit]

    # Card outline
    radius = 14
    try:
        draw.rounded_rectangle(
            [x, y, x + CARD_WIDTH, y + CARD_HEIGHT],
            radius=radius,
            fill=CARD_COLOR,
            outline=CARD_OUTLINE,
            width=3,
        )
    except Exception:
        draw.rectangle(
            [x, y, x + CARD_WIDTH, y + CARD_HEIGHT],
            fill=CARD_COLOR,
            outline=CARD_OUTLINE,
            width=3,
        )

    # Fonts
    small_font = get_font(32)
    big_font = get_font(74)

    # Rank + suit (top-left)
    draw.text((x + 10, y + 8), rank, font=small_font, fill=suit_color)
    draw.text((x + 10, y + 46), suit, font=small_font, fill=suit_color)

    # Big suit (center)
    w, h = text_size(draw, suit, big_font)
    cx = x + (CARD_WIDTH - w) // 2
    cy = y + (CARD_HEIGHT - h) // 2 - 8
    draw.text((cx, cy), suit, font=big_font, fill=suit_color)

    # Rank + suit (bottom-right)
    rank_w, rank_h = text_size(draw, rank, small_font)
    suit_w, suit_h = text_size(draw, suit, small_font)
    draw.text(
        (x + CARD_WIDTH - rank_w - 10, y + CARD_HEIGHT - rank_h - suit_h - 8),
        rank,
        font=small_font,
        fill=suit_color,
    )
    draw.text(
        (x + CARD_WIDTH - suit_w - 10, y + CARD_HEIGHT - suit_h - 8),
        suit,
        font=small_font,
        fill=suit_color,
    )


def render_hand_image(hand: List[Card], save_path: str) -> str:
    num_cards = len(hand)
    width = CARD_MARGIN + num_cards * (CARD_WIDTH + CARD_MARGIN)
    height = CARD_HEIGHT + 2 * CARD_MARGIN

    image = Image.new("RGB", (width, height), BACKGROUND_COLOR)
    draw = ImageDraw.Draw(image)

    for i, card in enumerate(hand):
        x = CARD_MARGIN + i * (CARD_WIDTH + CARD_MARGIN)
        y = CARD_MARGIN
        draw_card(draw, (x, y), card)

    image.save(save_path)
    return save_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Render a random poker hand as an image.")
    parser.add_argument("--num-cards", type=int, default=5, help="How many cards to draw (2..52).")
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed for reproducible hands.")
    parser.add_argument("--out", type=str, default="random_hand.png", help="Output image path.")
    args = parser.parse_args()

    hand = deal_random_hand(args.num_cards, seed=args.seed)
    print("Random hand:", hand)
    out_path = render_hand_image(hand, args.out)
    print(f"Saved: {out_path}")


if __name__ == "__main__":
    main()

