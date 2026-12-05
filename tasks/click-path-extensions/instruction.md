# Restrict `click.Path` to allowed file extensions

Tools that read configuration or data files usually only support a few
formats (`--config settings.yaml`). Today each command has to validate the
extension in a callback. Add a built-in way to restrict the file extensions
accepted by `click.Path`.

## Requirements

1. `click.Path` accepts a new keyword argument
   `allowed_extensions: Sequence[str] | None = None`.
   - `None` (the default) means no restriction; behaviour is unchanged.
   - Each entry may be written with or without the leading dot (`"json"` or
     `".json"`). Entries are normalised to lower case with a leading dot and
     stored, in the given order, as a tuple in the attribute
     `allowed_extensions` (`None` when not given).
   - An empty sequence raises `ValueError("allowed_extensions must not be empty.")`.
2. A value is accepted when the lower-cased final path component (the file
   name) ends with one of the allowed extensions **and** is longer than that
   extension (so `.json` on its own is rejected). Multi-part extensions such
   as `.tar.gz` therefore work. Matching is case-insensitive (`DATA.JSON`
   matches `.json`).
3. The extension check runs before any existence, type or permission
   checks, so a missing file with a wrong extension reports the extension
   error even when `exists=True`. It is skipped for `-` when `allow_dash` is
   enabled.
4. On failure, `ParamType.fail` is used (exit code 2 on the command line)
   with the message:

   `{Name} {filename!r} must have one of the extensions: {extensions}.`

   where `{Name}` is the type's name in title case (`File`, `Directory` or
   `Path`, as in the existing `Path` error messages) and `{extensions}` is
   the normalised list joined with `", "`, for example
   `File 'notes.txt' must have one of the extensions: .json, .yaml.`
5. Values that pass the check are returned exactly as before
   (`path_type`, `resolve_path`, etc. still apply).
6. `Path.to_info_dict()` output must not change (existing tooling compares
   it exactly).

Existing behaviour and the existing test suite must remain unchanged.
