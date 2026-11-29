pragma solidity ^0.8.20;

interface IPaymentHook {
    function onPayment(uint256 amount) external;
}

contract RefundDesk {
    mapping(address => uint256) public credit;
    bool private busy;

    modifier oneAtATime() {
        require(!busy, "busy");
        busy = true;
        _;
        busy = false;
    }

    function deposit() external payable oneAtATime {
        credit[msg.sender] += msg.value;
    }

    function refund() external oneAtATime {
        uint256 amount = credit[msg.sender];
        require(amount > 0, "nothing to refund");
        if (msg.sender.code.length > 0) {
            IPaymentHook(msg.sender).onPayment(amount);
        }
        (bool ok, ) = msg.sender.call{value: amount}("");
        require(ok, "send failed");
        credit[msg.sender] = 0;
    }
}
