from wtforms.validators import StopValidation


class Finite:
    """A real number only: Infinity and NaN are valid decimals, and one of them in a price or a
    budget would spoil every total it touches."""
    def __call__(self, form, field):
        if field.data is not None and not field.data.is_finite():
            field.data = None
            raise StopValidation('Invalid number.')
