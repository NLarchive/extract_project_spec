@decorate
async def decorated():
    return target()

@decorate
class Widget:
    @decorate
    def method(self):
        return target()

def target():
    return 1
