# Rhythm Heaven Touchless Buttons - sterowanie

Plik ROM:

`Rhythm Heaven Touchless Buttons.nds`

Sprawdzona suma SHA1:

`22E5696B27D9A443590836CEEA2213356B14A667`

## Przyciski

| Przycisk / kombinacja | Dzialanie |
| --- | --- |
| `A` | Zatwierdzanie i wybor w menu. W minigrach wykonuje akcje Touchless. |
| `B` | Cofanie i anulowanie w menu. W minigrach wykonuje akcje Touchless. |
| `X` / `Y` | Akcje Touchless w minigrach. |
| `D-Pad` | Nawigacja po menu, listach, slotach zapisu i opcjach. W minigrach zachowano zgodnosc z Touchless. |
| `A+B` | Przejscie z ekranu tytulowego. Trzeba wcisnac oba przyciski jednoczesnie; `Start` nie jest zamiennikiem. |
| `Select` | Pomijanie tutorialu lub dialogu, kiedy na ekranie jest dostepna ikona pominiecia. |
| `L+R` | Wlaczenie lub wylaczenie blokady ekranu dotykowego. Zablokowany dotyk jest calkowicie ignorowany. |
| `Start` | Brak dodanego globalnego skrotu; dziala tylko tam, gdzie obslugiwala go oryginalna gra lub Touchless. |

W konfiguracji DeSmuME znajdujacej sie w tym folderze DS-owe `A+B` odpowiada klawiszom `X+Z`.

## Ekran tytulowy

Oryginalny gest dotykowy pozostaje dostepny. Nad przyciskiem `Touch me!` widnieje dodatkowy napis `A+B OR SLIDE`.

Kod A+B korzysta z aktualnego wskaznika sceny, a nie stalego adresu RAM. Ekran tytulowy nalezy testowac po zimnym starcie ROM-u, nie ze starego savestate'u emulatora.

## Menu zapisu i Game Select

- Na liscie slotow `D-Pad` zmienia slot, `A` wybiera, a `B` wraca.
- W edytorze nazwy `D-Pad` porusza sie po klawiaturze, `A` wpisuje znak, a `B` anuluje.
- W potwierdzeniach `D-Pad` wybiera `Yes`/`No`, `A` zatwierdza, a `B` anuluje.
- W Game Select `D-Pad` przechodzi tylko po dostepnych grach, `A` wchodzi lub zatwierdza wybor, a `B` cofa.
- Dzwiek kursora Game Select jest o jeden polton wyzszy tylko dla aktualnego, aktywnego celu Perfect.

## Blokada dotyku

L+R wlacza blokade, a ponowne L+R ja wylacza. Oba stany maja rozne dzwieki potwierdzajace:

- blokada: efekt `53`;
- odblokowanie: efekt `54`.

Nie ma jeszcze uniwersalnego komunikatu tekstowego `locked/unlocked`. Wyswietlenie go bezpiecznie nad kazda minigra wymaga osobnej warstwy tekstowej wspolnej dla wszystkich overlayow.

## Perfect

Na liscie gier dzwiek ruchu kursora jest wyzszy o jeden polton tylko wtedy, gdy wskazana gra jest aktualnym celem aktywnej kampanii Perfect.

Gdy kampania Perfect nie jest aktywna albo dotyczy innej gry, dzwiek kursora pozostaje bez zmian.

## Dotyk

Funkcje Rhythm Heaven Touchless pozostaja dostepne, dopoki blokada L+R jest wylaczona. Dotyczy to ekranu tytulowego, menu oraz minigier.
