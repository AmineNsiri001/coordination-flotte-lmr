% Style BibTeX minimal (modèle ENISo) : chaque entrée @ref porte son texte déjà
% mis en forme dans le champ « texte ». Pas de tri : les références sortent
% dans l'ordre de leur première citation, et seules les références citées
% apparaissent.
ENTRY { texte } { } { }
FUNCTION {begin.bib} { "\begin{thebibliography}{99}" write$ newline$ }
FUNCTION {end.bib} { newline$ "\end{thebibliography}" write$ newline$ }
FUNCTION {ref} { "\bibitem{" cite$ * "}" * write$ newline$ texte write$ newline$ newline$ }
FUNCTION {default.type} { ref }
READ
EXECUTE {begin.bib}
ITERATE {call.type$}
EXECUTE {end.bib}
