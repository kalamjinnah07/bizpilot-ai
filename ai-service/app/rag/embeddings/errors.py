class EmbeddingProviderUnavailable(RuntimeError):
    """The configured embedding provider cannot be used (missing package, model or runtime).

    Messages never include credentials or file contents.
    """
