% fatos: genero(Filme, Genero)
genero(star_wars, ficcao_cientifica).
genero(star_wars, aventura).
genero(interstellar, ficcao_cientifica).
genero(interstellar, drama).
genero(blade_runner, ficcao_cientifica).
genero(blade_runner, suspense).
genero(matrix, ficcao_cientifica).
genero(matrix, acao).
genero(dune, ficcao_cientifica).
genero(dune, aventura).

% regra: recomendar(Filme, OutroGenero) - filmes de sci-fi que também tenham outro gênero (excluindo drama)
recomendar(Filme, OutroGenero) :-
    genero(Filme, ficcao_cientifica),
    genero(Filme, OutroGenero),
    OutroGenero \= ficcao_cientifica,
    OutroGenero \= drama.