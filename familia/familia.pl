% fatos: pai(Filho, Pai)
pai(maria, joao).
pai(pedro, joao).
pai(ana, joao).
pai(joao, antonio).

% fatos: mae(Filho, Mae)
mae(maria, tereza).
mae(pedro, tereza).
mae(ana, tereza).
mae(joao, carmem).

% sexo
masculino(joao).
masculino(pedro).
masculino(antonio).
feminino(maria).
feminino(ana).
feminino(tereza).
feminino(carmem).

% regras
irmao(X, Y) :-
    pai(X, P), pai(Y, P),
    mae(X, M), mae(Y, M),
    X \= Y.

irma(X, Y) :-
    irmao(X, Y),
    feminino(X).

irmao_ou_irma(X, Y) :-
    irmao(X, Y).

avo(Avo, Neto) :-
    (pai(Neto, Genitor); mae(Neto, Genitor)),
    (pai(Genitor, Avo); mae(Genitor, Avo)).

% tio/2 corrigido: usa variável única Genitor e chama irmao uma vez
tio(Tio, Sobrinho) :-
    (pai(Sobrinho, Genitor); mae(Sobrinho, Genitor)),
    irmao(Tio, Genitor).