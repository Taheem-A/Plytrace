PLAYER = "leshuriken1"
TACTIC = """[Event "Synthetic test fixture"]
[White "Fixture A"]
[Black "LeShuriken1"]
[WhiteElo "1020"]
[BlackElo "1000"]
[Date "2025.05.18"]
[UTCDate "2025.05.18"]
[UTCTime "12:01:00"]
[TimeControl "600+5"]
[Opening "Bishop's Opening"]
[Result "1-0"]

1. e4 {[%clk 0:10:02]} e5 {[%clk 0:10:01]} 2. Bc4 {[%clk 0:10:00]} Nc6 {[%clk 0:09:58]} 3. Qh5 {[%clk 0:09:59]} Nf6 {[%clk 0:09:56]} 4. Qxf7# 1-0"""
FOOL = """[Event "Synthetic test fixture"]
[White "LeShuriken1"]
[Black "Fixture B"]
[Date "2025.05.17"]
[TimeControl "600"]
[WhiteElo "995"]
[BlackElo "985"]
[Result "0-1"]

1. f3 e5 2. g4 Qh4# 0-1"""
OTHERS = """[Event "Synthetic test fixture"]
[White "Fixture C"]
[Black "LeShuriken1"]
[BlackElo "989"]
[Date "2025.05.16"]
[Opening "Queen's Gambit"]
[TimeControl "600"]
[Termination "White resigned"]
[Result "0-1"]

1. d4 d5 2. c4 e6 3. Nc3 Nf6 0-1

[Event "Synthetic test fixture"]
[White "LeShuriken1"]
[Black "Fixture D"]
[Date "2025.05.15"]
[WhiteElo "991"]
[TimeControl "600"]
[Opening "Italian Game"]
[Result "1/2-1/2"]

1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 1/2-1/2"""


def archive():
    return {
        "pgn": TACTIC,
        "white": {"username": "Fixture A", "rating": 1020, "result": "win"},
        "black": {"username": PLAYER, "rating": 1000, "result": "checkmated"},
        "time_control": "600+5",
        "time_class": "rapid",
        "rules": "chess",
        "rated": True,
        "end_time": 1747569876,
        "url": "https://www.chess.com/game/live/1234",
    }
