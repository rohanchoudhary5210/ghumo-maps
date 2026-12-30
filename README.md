# City packs for My Map

One small file for each city: its famous places and a road map that works without internet.

## Add a city

You need Python 3 and internet. Nothing else to install.

```
python make.py "Udaipur"
```

This writes `packs/udaipur.json` and `packs/udaipur-3d.json` (building outlines, loaded only by people who open the 3D map) and updates `packs/index.json`. Commit all three files and send them to the public repository [ghumo-maps](https://github.com/rohanchoudhary5210/ghumo-maps) (in the app's own repository: `sh publish-maps.sh`). The city then shows up in the app.

- Bigger area on the offline map: `python make.py "Udaipur" --km 9`
- Add places, corrected locations and missing roads you saved on your phone (in the app: Profile, Save backup): `python make.py "Udaipur" --from my-map-backup.json`
- Footpaths, steps and bridges are included, and islands count as land, so ways do not run over water.
- Run it again any time to refresh the roads. Places already in the file stay as you wrote them.

## Edit the places

Open `packs/<city>.json`. Each place is one line. After editing, raise the number in `"v"` near the top, then run `python make.py` to check the file and update the index.

| Field | What to write |
|---|---|
| `id` | short name in small letters, different for every place in the file |
| `name`, `type`, `text` | what people see |
| `lat`, `lon` | location |
| `cat` | `temple`, `tourist`, `food`, `hotel`, `hostel`, `shop`, `rail` (railway station), `station` (bus, taxi, airport), `rental`, `fuel`, `atm` or `medical` |
| `sub` | only for food: `famous`, `reels` or `bhandara` |
| `dish` | only for food: what it is famous for |
| `gates` | entries and exits: a list of `{"kind":"in","name":"Gate 4","lat":..,"lon":..}`, kind is `in`, `out`, `both` or `phone` (counter where phones are left) |
| `nophone` | only if phones are not allowed inside: where to leave them, in one or two sentences |
| `hours` | opening hours, up to six pairs: `[["04:30","13:00"],["16:00","21:15"]]`. Open all day: `[["00:00","00:00"]]`. Leave it out if you are not sure |
| `off` | days it is closed every week, `0` Sunday to `6` Saturday: `2` or `[1,2]` |
| `wiki` | title of its English Wikipedia page, if it has one |
| `photo` | name of a Wikimedia Commons photo, if it has no Wikipedia page |

The `near` list holds the stores, stations, rentals, petrol pumps, ATMs and medical places already on OpenStreetMap, as `[category, name, lat, lon]`. It is made again on every refresh, so put your own additions in `places`.

## Sources

- Roads, water and parks: © OpenStreetMap contributors, Open Database License (ODbL)
- Place details: Wikidata (CC0), Wikipedia (CC BY-SA)
- Opening hours in Ujjain: [Incredible India](https://www.incredibleindia.gov.in/en/madhya-pradesh/ujjain) and [MP Tourism](https://www.mptourism.com/10-best-places-to-visit-in-ujjain-madhya-pradesh.html), checked 30 Dec 2026
- Phone ban at Mahakaleshwar Temple: [Free Press Journal](https://www.freepressjournal.in/bhopal/mobile-phones-banned-at-ujjains-mahakaleshwar-temple-devotees-to-deposit-phones-before-entering-premises) and [Vistaar News](https://vistaarnews.com/madhya-pradesh/ujjain/ujjain-mahakal-mandir-protocol-darshan-discontinued-for-12-days-new-year-2027/), checked 31 Dec 2026. They name the counters but give no location: the pin is at Bada Ganesh Temple, next to Gate 4
- Photos stay on Wikimedia servers. The app shows the credit with each one.
