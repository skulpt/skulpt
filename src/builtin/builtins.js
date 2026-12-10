var $builtinmodule = function (name) {
    if (!Sk.__future__.python3) {
        throw new Sk.builtin.ImportError("No module named builtins");
    }
    return Sk.builtins;
};
