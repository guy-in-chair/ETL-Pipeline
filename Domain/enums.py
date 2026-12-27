from enum import Enum

class TextOptStatus(Enum):
    OPTED_IN = "1"
    OPTED_OUT = "2"
    NEITHER = "0"


class ReminderStatus(Enum):
    VALID = "Valid Reminder"
    CANNOT_BE_PHRASED = "Reminder Cannot Be Phrased"
    CANNOT_BE_CONTACTED = "Member cannot be contacted"


class MethodOfContact(Enum):
    PHONE = "Phone"
    EMAIL = "Email"
    TEXT = "Text"


class ContactMethodUsed(Enum):
    EMAIL = "Email"
    MOBILE = "Mobile"


CONTACT_METHOD_MAPPING = {
    MethodOfContact.PHONE: ContactMethodUsed.EMAIL,
    MethodOfContact.EMAIL: ContactMethodUsed.EMAIL,
    MethodOfContact.TEXT: ContactMethodUsed.MOBILE
}