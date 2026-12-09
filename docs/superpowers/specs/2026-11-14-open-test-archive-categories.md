# Open Test Archive categories -> PRISM survey categories (draft for the user's review)

Date: 2026-11-14. Status: draft. The archive (265 tests) has 32 category paths; a test can sit in several (112 of 265 do).
PRISM has 13 survey categories (the enum of `Study.Category`). Rules:

1. Every archive path of the test is kept in `Study.Keywords` (German, as the archive names it) so no information is lost.
2. `Study.Category` is the mapping of ONE path: the first in the precedence order below that the test has.
3. The catalogue report lists every test with its resulting category; the user corrects single tests (an override file
   `category-overrides.json`, id -> category, applied after the table).

## Table

| Archive path | PRISM category | n |
|---|---|---|
| Einstellungstests / Berufsbezogene Einstellungen | Educational & Occupational | 17 |
| Einstellungstests / Einstellungen zu Studium, Hochschule und Wissenschaft | Educational & Occupational | 12 |
| Einstellungstests / Gesellschafts- und umweltbezogene Einstellungen | Beliefs, Values & Worldview | 13 |
| Einstellungstests / Interaktionsdiagnostik (Familie, Paare) | Social, Relationships & Attachment | 15 |
| Einstellungstests / Schulbezogene Einstellungen | Educational & Occupational | 19 |
| Einstellungstests / Sonstige Einstellungstests | Other / Uncategorized | 9 |
| Einstellungstests / Soziale Einstellungen | Beliefs, Values & Worldview | 6 |
| Entwicklungstests | Autism & Neurodevelopmental | 7 |
| Intelligenztests | Cognitive & Executive Function | 1 |
| Interessentests | Educational & Occupational | 6 |
| Klinische Verfahren / Angst und Angststörungen | Mood, Anxiety & Clinical Screening | 14 |
| Klinische Verfahren / Depression und Suizidalität | Mood, Anxiety & Clinical Screening | 6 |
| Klinische Verfahren / Essstörung und Sucht | Addictive & Problematic Behaviors | 11 |
| Klinische Verfahren / Klinische Klassifikations- und Dokumentationssysteme | Other / Uncategorized | 2 |
| Klinische Verfahren / Mehrdimensionale klinische Persönlichkeitstests | Mood, Anxiety & Clinical Screening | 15 |
| Klinische Verfahren / Psychiatrische und Neuropsychologische Störungen | Mood, Anxiety & Clinical Screening | 7 |
| Klinische Verfahren / Psychosomatische Beschwerden | Sleep, Health & Physical | 18 |
| Klinische Verfahren / Sonstige Klinische Verfahren | Mood, Anxiety & Clinical Screening | 32 |
| Klinische Verfahren / Therapiebezogene Diagnostik | Mood, Anxiety & Clinical Screening | 21 |
| Klinische Verfahren / Wohlbefinden und Resilienz | Well-being & Life Satisfaction | 22 |
| Leistungs-, Fähigkeits- und Eignungstests | Cognitive & Executive Function | 3 |
| Persönlichkeitstests / Attribution und Kontrollüberzeugung | Beliefs, Values & Worldview | 10 |
| Persönlichkeitstests / Emotions-, Motivations- und Verhaltensstrukturen | Personality & Individual Differences | 10 |
| Persönlichkeitstests / Mehrdimensionale Persönlichkeit (Big Five-Modell) | Personality & Individual Differences | 10 |
| Persönlichkeitstests / Persönlichkeitstests zum Sozialverhalten | Social, Relationships & Attachment | 14 |
| Persönlichkeitstests / Persönlichkeitstests zur Angst | Mood, Anxiety & Clinical Screening | 11 |
| Persönlichkeitstests / Selbstkonzept | Self-Concept & Self-Esteem | 17 |
| Persönlichkeitstests / Sonstige Persönlichkeitstests | Personality & Individual Differences | 30 |
| Schulleistungstests | Educational & Occupational | 6 |
| Sensumotorische Fähigkeitstests | Cognitive & Executive Function | 1 |
| Sonstige Verfahren | Other / Uncategorized | 6 |
| Verhaltensskalen | Other / Uncategorized | 6 |

## Precedence (most specific first)

Self-Concept & Self-Esteem, Well-being & Life Satisfaction, Addictive & Problematic Behaviors, Autism & Neurodevelopmental,
Sleep, Health & Physical, Mood, Anxiety & Clinical Screening, Cognitive & Executive Function, Social, Relationships & Attachment,
Educational & Occupational, Beliefs, Values & Worldview, Personality & Individual Differences, Other / Uncategorized.

The Aggression, Antisocial & Dark Traits category has no archive counterpart; tests of that construct are found by the
`Konstrukt` field in the report and assigned by override. The 'Other' paths are only used when nothing else applies.

## Open points

- 'Mehrdimensionale klinische Persönlichkeitstests' and 'Therapiebezogene Diagnostik' are mapped to the clinical category;
  both are broad. Review in the report.
- Entwicklungstests -> Autism & Neurodevelopmental is the closest category, not an exact one.
