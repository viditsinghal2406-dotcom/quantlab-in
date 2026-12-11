"""Load results pickles, including ones written when the package was still called `app`."""
import pickle


class _Unpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if module == "app" or module.startswith("app."):
            module = "quantlab" + module[3:]
        return super().find_class(module, name)


def load_results(path):
    with open(path, "rb") as f:
        return _Unpickler(f).load()
