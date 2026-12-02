import Tkinter
import tkMessageBox
import tkFileDialog
import UserDict
import SimpleXMLRPCServer


class Settings(UserDict.UserDict):
    pass


def pick():
    name = tkFileDialog.askopenfilename()
    tkMessageBox.showinfo("picked", name)
    return name


if __name__ == "__main__":
    root = Tkinter.Tk()
    print "starting", Settings(), SimpleXMLRPCServer
    root.mainloop()
