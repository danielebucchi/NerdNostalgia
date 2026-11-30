/* In cima a ogni testo legale generato: e' una bozza finche' un
   professionista non l'ha rivista. Togliere il componente dalla pagina dopo
   la revisione. */
export function BozzaLegale() {
  return (
    <p
      role="note"
      className="rounded-xl border-2 border-dashed border-ink/30 bg-white/70 p-4 text-sm text-ink mb-8"
    >
      <strong>Bozza in attesa di revisione legale.</strong> Questo testo è una bozza preparata
      sulla base del funzionamento del sito e deve essere rivisto da un professionista prima di
      considerarsi definitivo.
    </p>
  );
}
