class Plugin:
    name = "plugin"
    priority = 0

    def can_handle(self, query, context=None):
        return 0.0

    def run(self, query, context=None):
        raise NotImplementedError
