# Offline trivia

In Bot Playground, use Grimm's `!trivia` for a fifteen-second round, or `!trivia categories` for the available categories. No AI key, network service or persistent score is needed.

| Command | Pool |
| --- | --- |
| `!trivia random` | Random available category, then a question |
| `!trivia math` | Generated addition, subtraction and multiplication |
| `!trivia science` | Physics, chemistry, biology and astronomy |
| `!trivia gaming` | Video game and tabletop game knowledge |
| `!trivia general` | General knowledge, geography, language and riddles |
| `!trivia squad` | Original humorous Grimm, Bloom and Curse questions |
| `!trivia custom` | Custom questions for the current server |

Answer in the same channel before the timer expires. Only the requester can submit an answer; capitalization and extra spaces do not affect matching, and commands don't count as answers. There is one active round per channel and at most 64 concurrent rounds per bot.

The bot owner can use `!addtrivia question | answer1 ; answer2` to add or update a custom question inside a server. Up to 200 distinct custom questions per server may be added; existing questions can still be corrected when the cap is reached. Only the question and accepted alternatives are stored, and no player answers are saved.
