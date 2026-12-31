/** Las mismas órdenes que admite el programa que compone el PDF (`documento.py`); una prueba lo comprueba. */
export const ORDENES = new Set(
  `
    alpha beta gamma delta epsilon varepsilon zeta eta theta vartheta iota kappa lambda mu nu xi pi varpi rho
    varrho sigma varsigma tau upsilon phi varphi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon
    Phi Psi Omega partial nabla infty hbar ell Re Im aleph emptyset varnothing forall exists nexists neg
    frac dfrac tfrac sqrt sum prod int iint iiint oint bigcup bigcap lim limsup liminf max min sup inf
    sin cos tan cot sec csc sinh cosh tanh arcsin arccos arctan ln log exp det dim ker arg gcd operatorname
    cdot cdots ldots dots vdots ddots times div pm mp ast star circ bullet cap cup setminus wedge vee oplus
    otimes perp parallel mid nmid angle triangle square prime dagger
    leq geq le ge neq ne lt gt ll gg approx sim simeq cong equiv propto in notin ni subset supset subseteq
    nrightarrow nRightarrow
    supseteq to rightarrow leftarrow leftrightarrow Rightarrow Leftarrow Leftrightarrow mapsto implies iff
    longrightarrow Longrightarrow uparrow downarrow Uparrow Downarrow nearrow searrow rightharpoonup xrightarrow therefore
    because left right big Big bigg Bigg bigl bigr Bigl Bigr not langle rangle lfloor rfloor lceil rceil lvert
    rvert vert
    Vert lVert rVert lbrace rbrace lbrack rbrack
    hat bar vec dot ddot tilde overline underline widehat widetilde overrightarrow overbrace underbrace
    overset underset stackrel substack binom boxed cancel
    mathbb mathcal mathbf mathrm mathit mathfrak mathscr boldsymbol text textbf textit rm bf displaystyle
    textstyle limits nolimits quad qquad begin end hline
  `
    .trim()
    .split(/\s+/),
);

export const ENTORNOS = new Set(
  "matrix pmatrix bmatrix vmatrix Vmatrix cases array aligned".split(" "),
);
