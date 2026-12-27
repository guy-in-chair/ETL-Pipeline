from enum import Enum


class ReminderTemplate(Enum):
    SEVEN_DAYS_BEFORE = (
        "1",
        "Dear <SALUTATION>, your <DESCRIPTION> payment of <PAYMENT AMOUNT> is due on <DUE DATE>."
    )

    ONE_DAY_BEFORE = (
        "2",
        "Dear <SALUTATION>, your <DESCRIPTION> payment of <PAYMENT AMOUNT> is due tomorrow."
    )

    ONE_DAY_AFTER = (
        "3",
        "Dear <SALUTATION>, your <DESCRIPTION> payment of <PAYMENT AMOUNT> was due on <DUE DATE>."
    )

    @property
    def template_id(self):
        return self.value[0]

    @property
    def message(self):
        return self.value[1]

    @classmethod
    def get_message(cls, template_id):
        for template in cls:
            if template.template_id == template_id:
                return template.message

        return None