pragma solidity ^0.8.20;

interface IPaymentHook {
    function onPayment(uint256 amount) external;
}

contract RefundDesk {
    mapping(address => uint256) public credit;

    function deposit() external payable {
        credit[msg.sender] += msg.value;
    }

    function refund() external {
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
