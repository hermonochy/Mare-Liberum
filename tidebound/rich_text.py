"""Word wrapping for dialogue, with *asterisks* marking italics."""
import re


def curl_quotes(text):
    """Turn typewriter quotation marks into printed ones."""
    text = re.sub(r'((?:^|[\s(\[\u2014])\*?)"(?=\S)', "\\1\u201c", text).replace('"', "\u201d")
    return re.sub(r"((?:^|[\s(\[\u2014\u201c])\*?)'(?=\S)", "\\1\u2018", text).replace("'", "\u2019")


def styled_words(text, base_italic=False):
    words = []
    italic = base_italic
    for raw in curl_quotes(text).split():
        pieces = raw.split("*")
        word = []
        for index, piece in enumerate(pieces):
            if index:
                italic = not italic
            if piece:
                word.append((piece, italic))
        words.append(word)
    return [word for word in words if word]


def wrap_styled_text(text, body, italic, width, base_italic=False, first_line_widths=None):
    """Return lines, each a list of (text, is_italic) runs.

    first_line_widths(row) can narrow individual rows, to flow text around a picture.
    """
    space = body.size(" ")[0]
    lines, line, used = [], [], 0
    for word in styled_words(text, base_italic):
        size = sum((italic if slanted else body).size(piece)[0] for piece, slanted in word)
        limit = first_line_widths(len(lines)) if first_line_widths else width
        if line and used + space + size > limit:
            lines.append(line)
            line, used = [], 0
        if line:
            line.append((" ", False))
            used += space
        line.extend(word)
        used += size
    if line:
        lines.append(line)
    return lines


def draw_styled_line(surface, line, position, body, italic, colour):
    x, y = position
    for piece, slanted in line:
        font = italic if slanted else body
        if piece != " ":
            surface.blit(font.render(piece, True, colour), (x, y))
        x += font.size(piece)[0]
