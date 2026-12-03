# Æra Skjerm

Infoskjerm for Æra Training Tønsberg (The Frame i lokalet).

- **Skjermen:** https://aeratraining.github.io/aera-skjerm/
- **Timeplan og påmeldte** hentes automatisk fra Wondr hvert 15. minutt (`data/wondr.json`, ikke rediger for hånd).
- **Alt annet innhold** står i `data/innhold.json`: beskjeder, dagens økt, «på gang», budskap, bursdager, medlemstall. Endringer vises på skjermen innen ca. 5–10 minutter.

## Slik endrer du innhold
Åpne `data/innhold.json` på GitHub → blyanten (Edit) → endre teksten mellom anførselstegnene → **Commit changes**.

- Ny linje i en liste skrives som `\n`, f.eks. `"Første beskjed\nAndre beskjed"`.
- Skriv `*ord*` for å farge ett ord i Marrakesh.
- `"vis"` slår hvert bilde av (`false`) eller på (`true`).

Eller be Claude om å gjøre det.
