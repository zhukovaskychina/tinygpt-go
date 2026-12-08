"""Train an ordinary GPT with independently switchable language, QK and value-readout losses."""
import name_value_identity
from train_binding_course import main


if __name__=="__main__":
    main(extension=name_value_identity)
