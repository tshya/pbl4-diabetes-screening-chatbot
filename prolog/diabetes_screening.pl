% patient data ------------------------------------------------
:- dynamic age/2, asian/1, bmi/2, family_history/1, high_bp/1,
           inactive/1, male/1, female/1, gest_diabetes/1,
           hba1c/2, fbg/2, ada_score/2.

:- dynamic known/1.

:- discontiguous age/2, asian/1, bmi/2, family_history/1,
                 high_bp/1, inactive/1, male/1, female/1,
                 gest_diabetes/1, hba1c/2, fbg/2, ada_score/2.

% Patient facts --------------------------------------------------
% Fasting glucose (fbg) is in mg/dL. HbA1c is in %

% Patient 1: amin
age(amin, 42).
asian(amin).
bmi(amin, 26).
family_history(amin).
inactive(amin).
male(amin).
fbg(amin, 110).
ada_score(amin, 6).

% Patient 2: sara
age(sara, 28).
asian(sara).
bmi(sara, 21).
female(sara).
gest_diabetes(sara).
inactive(sara).
fbg(sara, 130).
ada_score(sara, 2).

% Patient 3: ahmad
age(ahmad, 55).
asian(ahmad).
bmi(ahmad, 29).
male(ahmad).
high_bp(ahmad).
hba1c(ahmad, 6.6).
fbg(ahmad, 105).
ada_score(ahmad, 6).


% ============================================================
% 3a BACKWARD CHAINING

% R1: age 35 or older -> recommend screening
rec_screen(X) :- age(X, A), A >= 35.

% R2: Asian, BMI >= 23 and family history -> recommend screening
rec_screen(X) :- asian(X), bmi(X, B), B >= 23, family_history(X).

% R5: Asian, BMI >= 23 and high blood pressure -> recommend screening
rec_screen(X) :- asian(X), bmi(X, B), B >= 23, high_bp(X).

% R10: ADA score 5-11 -> high risk -> recommend screening
rec_screen(X) :- high_risk(X).

% R3: not exercising regularly -> risk factor
risk_factor(X) :- inactive(X).

% R4: woman with gestational diabetes -> recommend regular testing
rec_test(X) :- female(X), gest_diabetes(X).

% R6: prediabetes range
prediabetes(X) :- hba1c(X, H), H >= 5.7, H =< 6.4.
prediabetes(X) :- fbg(X, G), G >= 100, G =< 125.

% R7: diabetes range
diabetes_range(X) :- hba1c(X, H), H >= 6.5.
diabetes_range(X) :- fbg(X, G), G >= 126.
see_doctor(X) :- diabetes_range(X).

% R8: prediabetes -> annual testing
rec_annual(X) :- prediabetes(X).

% R9: ADA score 0-4 -> low risk
low_risk(X) :- ada_score(X, S), S >= 0, S =< 4.
advise_lifestyle(X) :- low_risk(X).

% R10: ADA score 5-11 -> high risk
high_risk(X) :- ada_score(X, S), S >= 5, S =< 11.


% ============================================================
% 3a FORWARD CHAINING

fc_rule(r1, rec_screen(X), (age(X, A), A >= 35)).
fc_rule(r2, rec_screen(X), (asian(X), bmi(X, B), B >= 23, family_history(X))).
fc_rule(r3, risk_factor(X), inactive(X)).
fc_rule(r4, rec_test(X), (female(X), gest_diabetes(X))).
fc_rule(r5, rec_screen(X), (asian(X), bmi(X, B), B >= 23, high_bp(X))).
fc_rule(r6a, prediabetes(X), (hba1c(X, H), H >= 5.7, H =< 6.4)).
fc_rule(r6b, prediabetes(X), (fbg(X, G), G >= 100, G =< 125)).
fc_rule(r7a, diabetes_range(X), (hba1c(X, H), H >= 6.5)).
fc_rule(r7b, diabetes_range(X), (fbg(X, G), G >= 126)).
fc_rule(r7c, see_doctor(X), known(diabetes_range(X))).
fc_rule(r8, rec_annual(X), known(prediabetes(X))).
fc_rule(r9a, low_risk(X), (ada_score(X, S), S >= 0, S =< 4)).
fc_rule(r9b, advise_lifestyle(X), known(low_risk(X))).
fc_rule(r10a, high_risk(X), (ada_score(X, S), S >= 5, S =< 11)).
fc_rule(r10b, rec_screen(X), known(high_risk(X))).

forward_chain :-
    retractall(known(_)),
    write('--- Forward chaining started ---'), nl,
    fc_loop,
    write('--- Forward chaining finished ---'), nl.

fc_loop :-
    (   fc_rule(Name, Head, Body),
        call(Body),
        \+ known(Head)
    ->  assertz(known(Head)),
        format('  Rule ~w fired: ~w~n', [Name, Head]),
        fc_loop
    ;   true
    ).

show_known :-
    forall(known(F), (write(F), nl)).


% ============================================================
% 7 - CONFLICT RESOLUTION

% Scenario 1: Doctor advice has highest priority
final_advice(X, see_doctor_first) :- see_doctor(X), !.
final_advice(X, screening) :- high_risk(X), !.
final_advice(X, healthy_lifestyle) :- low_risk(X), !.
final_advice(_, need_more_information).

% Scenario 2: More serious glucose result takes priority
final_category(X, diabetes_range) :- diabetes_range(X), !.
final_category(X, prediabetes) :- prediabetes(X), !.
final_category(X, normal) :- (hba1c(X, _) ; fbg(X, _)), !.
final_category(_, no_glucose_result).



% ============================================================
% 3d BACKTRACKING

bt(true) :- !.
bt((A, B)) :- !, bt(A), bt(B).
bt((A ; B)) :- !, (bt(A) ; bt(B)).
bt(G) :-
    is_test(G), !,
    (   call(G)
    ->  format('    Test passed: ~w~n', [G])
    ;   format('    Test failed: ~w~n', [G]), fail
    ).
bt(G) :-
    format('Call: ~w~n', [G]),
    (   clause(G, Body),
        format('  Try clause, body is: ~w~n', [Body]),
        bt(Body),
        format('Exit: ~w~n', [G]),
        (   true
        ;   format('Redo: ~w~n', [G]), fail
        )
    ;   format('Fail: ~w~n', [G]), fail
    ).

is_test(G) :-
    compound(G),
    functor(G, Op, 2),
    memberchk(Op, [>=, =<, <, >, =:=, =\=]).



/** <examples>
3)  ======================================
?- high_risk(amin). ---------- Query tests
?- rec_screen(amin).
?- rec_annual(amin).
?- bt(high_risk(amin)). -------- Backtracking
?- bt(rec_screen(amin)).
?- bt(rec_annual(amin)).
?- forward_chain. ---------- Forward chaining
?- show_known.
?- known(rec_annual(amin)).

7) Conflict resolution ======================================
?- low_risk(sara), see_doctor(sara). ------- Scenario 1
?- final_advice(sara, A).
?- prediabetes(ahmad), diabetes_range(ahmad).---- Scenario 2
?- see_doctor(ahmad).
?- final_category(ahmad, C).
?- final_advice(ahmad, A).
--------------------------
?- rec_test(sara).
?- risk_factor(amin).
?- low_risk(sara).
?- advise_lifestyle(sara).
?- high_risk(ahmad).


*/
