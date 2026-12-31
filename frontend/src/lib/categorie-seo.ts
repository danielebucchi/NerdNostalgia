/* Le pagine categoria (/categoria/[slug]): titolo, H1 e un paragrafo per
 * Google e per chi arriva da una ricerca. Le categorie senza testo qui hanno
 * comunque la loro pagina, con un testo generico, ma non vanno in sitemap. */

export interface TestoCategoria {
  titolo: string;      // <title> (il nome del sito lo aggiunge il template)
  h1: string;
  intro: string;       // anche meta description: max ~160 caratteri
}

export const TESTI_CATEGORIA: Record<string, TestoCategoria> = {
  videogiochi: {
    titolo: "Videogiochi retro e console usate",
    h1: "Videogiochi retro e console",
    intro: "Videogiochi originali per PlayStation, Nintendo, Game Boy, Xbox e Sega, console e accessori: " +
      "pezzi usati testati, foto reali e spedizione tracciata in tutta Italia.",
  },
  giochi: {
    titolo: "Videogiochi usati originali PAL",
    h1: "Videogiochi usati originali",
    intro: "Giochi originali PAL per PS1, PS2, PS3, Nintendo DS, Wii, Game Boy e altre console, " +
      "testati e funzionanti, con foto del pezzo vero e indicazione di custodia e manuale.",
  },
  console: {
    titolo: "Console retro usate",
    h1: "Console retro usate",
    intro: "Console usate testate: Game Boy, Nintendo DS, PlayStation e altre, con foto reali " +
      "e la descrizione di cosa c'è nella confezione.",
  },
  accessori: {
    titolo: "Accessori per console retro",
    h1: "Accessori per console",
    intro: "Controller, cavi, caricatori e memory card originali per console retro, provati prima della spedizione.",
  },
  carte: {
    titolo: "Carte collezionabili: Pokémon, Yu-Gi-Oh!, Magic",
    h1: "Carte collezionabili",
    intro: "Carte singole Pokémon, Yu-Gi-Oh! e Magic: The Gathering, con condizione, lingua ed espansione " +
      "indicate e scansioni fronte e retro di ogni carta.",
  },
  pokemon: {
    titolo: "Carte Pokémon singole",
    h1: "Carte Pokémon singole",
    intro: "Carte Pokémon singole dal Set Base alle espansioni recenti: condizione verificata, lingua ed " +
      "espansione indicate, scansione di fronte e retro. Spedizione protetta.",
  },
  "yu-gi-oh": {
    titolo: "Carte Yu-Gi-Oh! singole",
    h1: "Carte Yu-Gi-Oh! singole",
    intro: "Carte Yu-Gi-Oh! singole con condizione e lingua indicate, dalle prime espansioni in poi.",
  },
  "magic-the-gathering": {
    titolo: "Carte Magic: The Gathering singole",
    h1: "Carte Magic: The Gathering",
    intro: "Carte Magic: The Gathering singole, con condizione e lingua indicate e foto della carta.",
  },
  "funko-pop": {
    titolo: "Funko Pop da collezione",
    h1: "Funko Pop",
    intro: "Funko Pop da collezione di anime, film, videogiochi e serie TV, con lo stato della scatola indicato.",
  },
  nerdate: {
    titolo: "Gadget nerd, action figure e Funko Pop",
    h1: "Nerdate: gadget e collezionismo",
    intro: "Action figure, Funko Pop, modellini, peluche, giochi da tavolo e gadget nerd da collezione.",
  },
  giocattoli: {
    titolo: "Giocattoli anni 90 e 2000: Gormiti, Bakugan, Beyblade",
    h1: "Giocattoli vintage",
    intro: "Gormiti, Bakugan, Beyblade e altri giocattoli anni 90 e 2000, usati e da collezione.",
  },
  fumetti: {
    titolo: "Fumetti Marvel, Disney e Pokémon",
    h1: "Fumetti",
    intro: "Fumetti Marvel, Disney, Pokémon e altri, usati e da collezione, con lo stato indicato.",
  },
  libri: {
    titolo: "Libri e guide per nerd",
    h1: "Libri",
    intro: "Libri, guide strategiche e manuali per appassionati di videogiochi, fumetti e cultura nerd.",
  },
};

export function testoCategoria(slug: string, nome: string): TestoCategoria {
  return TESTI_CATEGORIA[slug] ?? {
    titolo: `${nome} usati e da collezione`,
    h1: nome,
    intro: `${nome}: pezzi usati e da collezione selezionati da NerdNostalgia, con foto reali e spedizione tracciata.`,
  };
}
