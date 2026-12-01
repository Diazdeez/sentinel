class ThinkFilter:
    """
    Removes <think>...</think> sections from streamed AI responses.

    Supports tags split across multiple streaming chunks.
    """

    OPEN_TAG = "<think>"
    CLOSE_TAG = "</think>"

    def __init__(self):
        self.buffer = ""
        self.inside_thinking = False

    def feed(self, text):
        """
        Process an incoming streaming chunk.
        Returns only text that should be displayed.
        """

        if not text:
            return ""

        self.buffer += text
        output = ""

        while True:

            lower_buffer = self.buffer.lower()

            if self.inside_thinking:

                position = lower_buffer.find(self.CLOSE_TAG)

                if position == -1:

                    # Keep a small suffix in case the closing
                    # tag is split across streaming chunks.
                    keep = len(self.CLOSE_TAG) - 1
                    self.buffer = self.buffer[-keep:]

                    break

                # Discard everything inside the thinking section.
                self.buffer = self.buffer[
                    position + len(self.CLOSE_TAG):
                ]

                self.inside_thinking = False

                continue

            position = lower_buffer.find(self.OPEN_TAG)

            if position != -1:

                # Preserve text before the thinking section.
                output += self.buffer[:position]

                # Remove the opening tag.
                self.buffer = self.buffer[
                    position + len(self.OPEN_TAG):
                ]

                self.inside_thinking = True

                continue

            # No opening tag found yet.
            # Hold enough characters to detect a split tag.
            keep = len(self.OPEN_TAG) - 1

            if len(self.buffer) > keep:

                output += self.buffer[:-keep]

                self.buffer = self.buffer[-keep:]

            break

        return output

    def finish(self):
        """
        Flush remaining text after streaming finishes.
        Never releases unfinished internal reasoning.
        """

        if self.inside_thinking:
            self.buffer = ""
            return ""

        remaining = self.buffer
        self.buffer = ""

        return remaining