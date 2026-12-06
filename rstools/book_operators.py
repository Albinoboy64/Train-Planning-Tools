"""The operators a station working book can be made for: {key: (operator name on the book, its default services
line)}. A module of its own, so the window can show them when it opens without loading the station book code
(rstools.stationbook pulls in the XML and Stats Pack readers)."""

BOOK_OPERATORS = {"TLGN": ("GTR(TLGN)", "Thameslink and Great Northern services only"),
                  "SNGX": ("GTR(SNGX)", "Southern and Gatwick Express services only"),
                  "GTR": ("GTR", "")}
